"""Frozen cross-domain VTSR experiment. No production type/limit updates."""
import argparse
import ast
import hashlib
import json
import math
import time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
from refinement import iou

MODEL_SHA = '08586b55e8761ba257035a4c1fcd12aeec5ae5206eb737f4fe16029e64c01854'


def prepare(rgb):
    h,w = rgb.shape[:2]
    scale = min(640/w,640/h)
    nw,nh = round(w*scale),round(h*scale)
    left,top = (640-nw)//2,(640-nh)//2
    canvas = np.full((640,640,3),114,np.uint8)
    canvas[top:top+nh,left:left+nw] = cv2.resize(rgb,(nw,nh),interpolation=cv2.INTER_LINEAR)
    return np.ascontiguousarray(canvas.transpose(2,0,1)[None],dtype=np.float32)/255, (scale,left,top,w,h)


def decode(raw, transform, names, threshold=.25):
    if raw.shape != (1,4+len(names),8400) or not np.isfinite(raw).all():
        raise ValueError('Unexpected detector output')
    scale,left,top,w,h = transform
    rows = raw[0].T
    classes = rows[:,4:].argmax(axis=1)
    scores = rows[np.arange(len(rows)),4+classes]
    detections = []
    for index in np.flatnonzero(scores >= threshold):
        cx,cy,bw,bh = rows[index,:4]
        if bw <= 0 or bh <= 0: continue
        box = [float(np.clip((cx-bw/2-left)/scale/w,0,1)),
               float(np.clip((cy-bh/2-top)/scale/h,0,1)),
               float(np.clip((cx+bw/2-left)/scale/w,0,1)),
               float(np.clip((cy+bh/2-top)/scale/h,0,1))]
        if box[0]>=box[2] or box[1]>=box[3]: continue
        label = names[int(classes[index])]
        detections.append(dict(box=box,score=float(scores[index]),modelClass=label))
    kept = []
    for obj in sorted(detections,key=lambda d:d['score'],reverse=True):
        if not any(obj['modelClass']==old['modelClass'] and iou(obj['box'],old['box'])>.45 for old in kept):
            kept.append(obj)
        if len(kept)>=300: break
    return kept


def context_bounds(box, w, h):
    a,b,c,d = box
    cx,cy = (a+c)*w/2,(b+d)*h/2
    bw,bh = max(128,(c-a)*w*4),max(128,(d-b)*h*4)
    return (max(0,math.floor(cx-bw/2)),max(0,math.floor(cy-bh/2)),
            min(w,math.ceil(cx+bw/2)),min(h,math.ceil(cy+bh/2)))


def restore(box, bounds, w, h):
    x,y,x2,y2 = bounds
    a,b,c,d = box
    return [(x+a*(x2-x))/w,(y+b*(y2-y))/h,(x+c*(x2-x))/w,(y+d*(y2-y))/h]


def main():
    import onnxruntime as ort
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('cases',type=Path,nargs='+')
    args = p.parse_args()
    if args.output.exists(): raise ValueError('Output exists')
    model = Path(__file__).parent/'models/vtsr-experiment/vtsr_int8.onnx'
    if hashlib.sha256(model.read_bytes()).hexdigest()!=MODEL_SHA: raise ValueError('Model hash mismatch')
    options = ort.SessionOptions()
    options.intra_op_num_threads=4
    options.inter_op_num_threads=1
    engine = ort.InferenceSession(str(model),options,providers=['CPUExecutionProvider'])
    if engine.get_inputs()[0].shape!=[1,3,640,640]: raise ValueError('Unexpected input')
    names = ast.literal_eval(engine.get_modelmeta().custom_metadata_map['names'])
    if sorted(names)!=list(range(56)) or names[17]!='P-127': raise ValueError('Unexpected label mapping')
    args.output.mkdir(parents=True)
    rows,inputs,cache = [],[],{}
    for source_index,path in enumerate(args.cases):
        raw = path.read_bytes()
        inputs.append(dict(path=str(path.resolve()),sha256=hashlib.sha256(raw).hexdigest()))
        for case in json.loads(raw)['cases']:
            frame = case['frame'] if 'frame' in case else case['context'][1]
            image_path = path.parent/frame['image']
            if abs(frame['actualTime']-case['time'])>1e-5: raise ValueError('Frame mismatch')
            if hashlib.sha256(image_path.read_bytes()).hexdigest()!=frame['imageSha256']: raise ValueError('Image changed')
            a,b,c,d=case['box']
            if not 0<=a<c<=1 or not 0<=b<d<=1: raise ValueError('Invalid box')
            image=Image.open(image_path).convert('RGB')
            w,h=image.size
            for mode,bounds in [('full',(0,0,w,h)),('context',context_bounds(case['box'],w,h))]:
                key=(frame['imageSha256'],bounds)
                if key not in cache:
                    tensor,transform=prepare(np.asarray(image.crop(bounds)))
                    start=time.perf_counter()
                    raw_output=engine.run(None,{engine.get_inputs()[0].name:tensor})[0]
                    elapsed=time.perf_counter()-start
                    predictions=decode(raw_output,transform,names)
                    for obj in predictions: obj['box']=restore(obj['box'],bounds,w,h)
                    cache[key]=(predictions,elapsed)
                predictions,elapsed=cache[key]
                matches=[dict(obj,overlap=iou(obj['box'],case['box'])) for obj in predictions
                         if iou(obj['box'],case['box'])>=.3]
                rows.append(dict(sourceIndex=source_index,caseId=case['id'],sessionId=case['sessionId'],
                    time=case['time'],imageSha256=frame['imageSha256'],candidateBox=case['box'],
                    mode=mode,cropPixels=bounds,predictions=predictions,matches=matches,inferenceSeconds=elapsed,
                    objectType='unknown',applicability='unknown',effectiveSpeedLimitKmh=None))
                if mode=='context':
                    preview=image.copy()
                    draw=ImageDraw.Draw(preview)
                    draw.rectangle((a*w,b*h,c*w,d*h),outline='cyan',width=2)
                    for obj in predictions:
                        x,y,x2,y2=obj['box']
                        draw.rectangle((x*w,y*h,x2*w,y2*h),outline='yellow',width=2)
                        draw.text((x*w,max(0,y*h-13)),f'{obj["modelClass"]} {obj["score"]:.2f}',fill='yellow')
                    preview.crop(bounds).resize((512,512)).save(args.output/f'{source_index}-{case["id"]}.png')
            print(json.dumps({'source':source_index,'id':case['id'],'matches':{
                r['mode']:[[o['modelClass'],round(o['score'],3)] for o in r['matches']] for r in rows[-2:]}}),flush=True)
    result=dict(modelSha256=MODEL_SHA,modelMetadata=engine.get_modelmeta().custom_metadata_map,
        onnxruntime=ort.__version__,inputs=inputs,confidenceThreshold=.25,nmsIoU=.45,matchIoU=.3,
        scope='Cross-domain development samples; no exhaustive truth, not production',
        uniqueInferences=len(cache),rows=rows)
    (args.output/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__': main()
