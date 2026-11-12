"""Evaluate the existing YOLOP road-vehicle head without changing production."""
import argparse
import copy
import hashlib
import json
import time
import uuid
from pathlib import Path

import numpy as np

from audit_fusion_errors import filter_supplemental
from evaluate_vehicles import evaluate
from experiment_crop import crop_bounds, remap
from experiment_fusion import fuse
from perception import MODELS, letterbox, normalized_boxes, signature, write_json
from refinement import transform


def decode(raw, image_size, transform, threshold):
    if raw.ndim!=2 or raw.shape[1]!=6 or not np.all(np.isfinite(raw)):
        raise ValueError('Expected finite decoded YOLOP Nx6 output')
    # YOLOP exports decoded xywh; unlike YOLOX, no stride/grid decoding is needed.
    objects=normalized_boxes(raw[:,:4],raw[:,4]*raw[:,5],np.full(len(raw),2),image_size,transform,threshold)
    for obj in objects:
        obj.update(label='机动车',displayLabel='机动车',modelClassId=0,
                   classMapping='YOLOP car/bus/truck/train group mapped to vehicle evaluation slot 2; subtype unknown')
    return objects


class Detector:
    def __init__(self):
        import onnxruntime as ort
        options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(MODELS/'yolop-640.onnx'),options,providers=['CPUExecutionProvider'])
        self.sha=hashlib.sha256((MODELS/'yolop-640.onnx').read_bytes()).hexdigest()

    def infer(self,rgb,threshold):
        image,transform=letterbox(rgb,True)
        image=(image/255-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
        raw=self.session.run(['det_out'],{self.session.get_inputs()[0].name:np.ascontiguousarray(image.transpose(2,0,1)[None])})[0]
        if raw.shape!=(1,25200,6):raise ValueError('Unexpected YOLOP output shape')
        return decode(raw[0],(rgb.shape[1],rgb.shape[0]),transform,threshold)


def main():
    from PIL import Image,ImageDraw
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    reports=args.root/'adas-recorder/reports'
    annotation=reports/'20261020_channel_order/annotation-snapshot.json'
    dataset=json.loads(annotation.read_text(encoding='utf-8'))
    detector=Detector();methods={k:{} for k in ('s_bgr_fusion','yolop_full','yolop_fusion','yolop_existing_filter')}
    elapsed={}
    for sid in ('20261016_073745','20261016_181748'):
        base=json.loads((reports/f'20261020_channel_order/s_BGR-{sid}-full.json').read_text(encoding='utf-8'))
        if signature(args.root/sid)!=base['sourceSignature'] or detector.sha!=base['modelSha256']['yolop-640.onnx']:raise ValueError('Source/model changed')
        methods['s_bgr_fusion'][sid]=json.loads((reports/f'20261020_channel_order/s_BGR-{sid}-fusion.json').read_text(encoding='utf-8'))
        full=copy.deepcopy(base)
        full.update(id=str(uuid.uuid4()),parentRunId=base['id'],model='YOLOP vehicle head (experimental)',
                    modelSha256={'yolop-640.onnx':detector.sha},detectorVariant={'model':'yolop-640.onnx','scope':'annotated_frames_only','inputOrder':'RGB'})
        crop=copy.deepcopy(full);roi=[.25,.30,.75,.80];bounds=crop_bounds(roi,*base['imageSize'])
        crop.update(id=str(uuid.uuid4()),parentRunId=full['id'],experiment={'kind':'crop_only','roi':roi,'pixelBounds':list(bounds)})
        started=time.monotonic()
        for frame,local in zip(full['frames'],crop['frames']):
            sample=next(s for s in dataset['samples'] if s['sessionId']==sid and abs(s['time']-frame['time'])<1e-6)
            path=reports/'20261018_vehicle_eval'/sample['image']
            if hashlib.sha256(path.read_bytes()).hexdigest()!=sample['imageSha256']:raise ValueError('Image changed')
            image=Image.open(path).convert('RGB');rgb=np.asarray(image)
            if list(image.size)!=base['imageSize']:raise ValueError('Image size mismatch')
            frame['objects']=detector.infer(rgb,base['params']['threshold'])
            x1,y1,x2,y2=bounds
            local['objects']=remap(detector.infer(rgb[y1:y2,x1:x2],base['params']['threshold']),bounds,*base['imageSize'])
            draw=ImageDraw.Draw(image)
            for obj in frame['objects']:draw.rectangle(tuple(v*image.size[i%2] for i,v in enumerate(obj['box'])),outline='#ffd54a',width=2)
            for obj in sample['objects']:draw.rectangle(tuple(v*image.size[i%2] for i,v in enumerate(obj['box'])),outline='#40e889',width=1)
            image.save(args.output/f'{sample["id"]}-full.jpg',quality=94)
        elapsed[sid]=time.monotonic()-started
        for run in (full,crop):run['objectCount']=sum(len(f['objects']) for f in run['frames'])
        fused=filter_supplemental(fuse(full,crop),.45);fused['experiment']['scope']='annotated_frames_only'
        refined=copy.deepcopy(full)
        refined.update(id=str(uuid.uuid4()),parentRunId=full['id'],frames=transform(full['frames']),
                       experiment={'kind':'existing_refinement','scope':'annotated_frames_only'})
        refined['objectCount']=sum(len(f['objects']) for f in refined['frames'])
        for name,run in (('yolop_full',full),('yolop_fusion',fused),('yolop_existing_filter',refined)):
            methods[name][sid]=run;write_json(args.output/f'{name}-{sid}.json',run)
    scores={}
    for name,runs in methods.items():
        scores[name]=evaluate(dataset,runs)
        scores[name]['groups']={g:evaluate(dict(dataset,samples=[s for s in dataset['samples'] if s['id'].startswith(g)]),runs) for g in ('day','night')}
    write_json(args.output/'scores.json',{'methods':scores,'secondsFullPlusCropIncludingImages':elapsed,'modelSha256':detector.sha,
                'annotationSha256':hashlib.sha256(annotation.read_bytes()).hexdigest()})
    write_json(args.output/'annotation-snapshot.json',dataset)
    print(json.dumps({name:{k:s[k] for k in ('tp','fp','fn','precision','recall')} for name,s in scores.items()},indent=2))


if __name__=='__main__':main()
