"""Attach road-mask context while preserving every existing prediction."""
import argparse
import json
from pathlib import Path

import numpy as np

from experiment_crop import run
from experiment_yolop_objects import Detector
from perception import letterbox, write_json
from road_context import contact, polygons


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('baseline',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    baseline=json.loads(args.baseline.read_text(encoding='utf-8'))
    detector=Detector()
    if detector.sha!=baseline['modelSha256']['yolop-640.onnx']:raise ValueError('YOLOP changed')
    contexts=[]
    class Adapter:
        model_info=baseline['modelSha256']
        def infer(self,rgb,params):
            image,transform=letterbox(rgb,True)
            image=(image/255-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
            output=detector.session.run(['drive_area_seg'],{detector.session.get_inputs()[0].name:np.ascontiguousarray(image.transpose(2,0,1)[None])})[0]
            if output.shape!=(1,2,640,640) or not np.isfinite(output).all():raise ValueError('Invalid road output')
            _,left,top,w,h=transform
            mask=(output[0,1,top:top+h,left:left+w]>output[0,0,top:top+h,left:left+w]).astype(np.uint8)
            frame=baseline['frames'][len(contexts)]
            context={'polygons':polygons(mask),'coverage':float(mask.mean()),'maskSize':[w,h],
                     'objectContacts':[contact(mask,o['box']) if o['classId'] in (2,5,6,7) else None for o in frame['objects']]}
            contexts.append(context)
            return {'objects':frame['objects']}
    result=run(Adapter(),args.root/baseline['sessionId'],baseline,[0,0,1,1]);result.pop('experiment')
    for frame,source,context in zip(result['frames'],baseline['frames'],contexts):
        # The decoder helper rounds boxes; restore exact original objects before attaching evidence.
        import copy
        frame['objects']=copy.deepcopy(source['objects'])
        for obj,description in zip(frame['objects'],context.pop('objectContacts')):
            if description is not None:obj['roadContact']=description
        frame['roadContext']=context
    result['roadContextPolicy']={'version':'yolop-road-context-v1','fillRule':'evenodd','mask':'YOLOP class1 > class0',
                                 'scope':'Image segmentation only; no lane direction, metric geometry or risk classification',
                                 'objects':'All original detections, scores and boxes preserved'}
    write_json(args.output,result)
    print(json.dumps({'id':result['id'],'frames':len(result['frames']),'objects':result['objectCount'],'seconds':result['elapsedSeconds']}))


if __name__=='__main__':main()
