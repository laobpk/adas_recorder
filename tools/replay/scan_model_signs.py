"""Sample full video frames independently of color candidates; offline experiment."""
import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from experiment_sign_detector import MODEL_SHA,prepare,decode
from mine_perception_cases import extract
from perception import signature


def times(duration,step):
    if not math.isfinite(duration) or duration<=0 or not math.isfinite(step) or step<1:
        raise ValueError('Invalid sampling interval')
    return np.arange(0,max(0,duration-.2),step).tolist()


def main():
    import av
    import onnxruntime as ort
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('session',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--step',type=float,default=30)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Output exists')
    times(1,a.step)
    model=Path(__file__).parent/'models/vtsr-experiment/vtsr_int8.onnx'
    if hashlib.sha256(model.read_bytes()).hexdigest()!=MODEL_SHA:raise ValueError('Model changed')
    options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
    engine=ort.InferenceSession(str(model),options,providers=['CPUExecutionProvider'])
    names=ast.literal_eval(engine.get_modelmeta().custom_metadata_map['names'])
    if engine.get_inputs()[0].shape!=[1,3,640,640] or names.get(17)!='P-127':raise ValueError('Unexpected model interface')
    original=signature(a.session);a.output.mkdir(parents=True);frames=[];cases=[]
    with av.open(str(a.session/'camera.mp4')) as container:
        stream=container.streams.video[0];duration=float(stream.duration*stream.time_base)
        for index,t in enumerate(times(duration,a.step)):
            image,actual=extract(container,stream,t);rgb=np.asarray(image)
            tensor,transform=prepare(rgb)
            predictions=decode(engine.run(None,{engine.get_inputs()[0].name:tensor})[0],transform,names)
            selected=[r for r in predictions if r['modelClass']=='P-127']
            record=dict(index=index,requestedTime=t,actualTime=actual,
                rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(),imageSize=list(image.size),predictions=predictions)
            if selected:
                filename=f'frame-{index:04d}.png';image.save(a.output/filename)
                frame=dict(actualTime=actual,image=filename,imageSha256=hashlib.sha256((a.output/filename).read_bytes()).hexdigest())
                record['frame']=frame
                for obj in selected:
                    cases.append(dict(id=f'model-candidate-{len(cases):03d}',sessionId=a.session.name,time=actual,
                        box=obj['box'],frame=frame,proposalModelScore=obj['score'],
                        proposalSource='independent_full_frame',signType='unknown',groundTruth=False))
            frames.append(record)
            if (index+1)%25==0: print(json.dumps({'frames':index+1,'proposals':len(cases)}),flush=True)
    if signature(a.session)!=original:raise ValueError('Video changed')
    common=dict(sourceSignature=original,sessionId=a.session.name,modelSha256=MODEL_SHA,
        stepSeconds=a.step,scannedFrames=len(frames),durationSeconds=duration,
        scope='Sparse full-frame model proposals, no color prefilter, not exhaustive detection',
        onnxruntime=ort.__version__,confidenceThreshold=.25)
    (a.output/'cases.json').write_text(json.dumps(dict(common,cases=cases),indent=2),encoding='utf-8')
    (a.output/'scan.json').write_text(json.dumps(dict(common,frames=frames),indent=2),encoding='utf-8')
    print(json.dumps({'frames':len(frames),'proposals':len(cases)}))


if __name__=='__main__':main()
