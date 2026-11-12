"""Run vehicle-only YOLOP on exact sampled frames; preserve lane results."""
import argparse
import json
from pathlib import Path

from experiment_crop import run
from experiment_yolop_objects import Detector
from perception import write_json


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('baseline',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    baseline=json.loads(args.baseline.read_text(encoding='utf-8'))
    detector=Detector()
    if detector.sha!=baseline['modelSha256']['yolop-640.onnx']:raise ValueError('YOLOP model mismatch')
    class Adapter:
        model_info=baseline['modelSha256']
        def infer(self,rgb,params):return {'objects':detector.infer(rgb,params['threshold'])}
    result=run(Adapter(),args.root/baseline['sessionId'],baseline,[0,0,1,1])
    result.pop('experiment')
    result.update(model='YOLOP vehicle head (experimental)',modelSha256={'yolop-640.onnx':detector.sha},
                  detectorVariant={'model':'yolop-640.onnx','inputOrder':'RGB','scope':'full_sampled_interval',
                                   'classes':'car/bus/truck/train grouped; no pedestrian or traffic signal coverage',
                                   'lanes':'Copied unchanged from baseline'})
    write_json(args.output,result)
    print(json.dumps({k:result[k] for k in ('id','sessionId','processedFrames','objectCount','elapsedSeconds')}))


if __name__=='__main__':main()
