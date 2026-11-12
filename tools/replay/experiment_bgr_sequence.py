"""Run the isolated YOLOX-S BGR candidate on all existing sampled frames."""
import argparse
import json
from pathlib import Path

from audit_fusion_errors import filter_supplemental
from experiment_crop import run
from experiment_detector_models import Detector
from experiment_fusion import fuse
from perception import MODELS, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('baseline',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    detector = Detector(MODELS/'yolox.onnx')
    if detector.sha != baseline['modelSha256']['yolox.onnx']:
        raise ValueError('Baseline model differs')
    class Adapter:
        model_info = baseline['modelSha256']
        def infer(self,rgb,params):
            return {'objects':detector.infer(rgb,'BGR',params['threshold'])}
    full = run(Adapter(),args.root/baseline['sessionId'],baseline,[0,0,1,1])
    full.pop('experiment')
    full['detectorVariant'] = {'model':'yolox.onnx','inputOrder':'BGR','scope':'full_sampled_interval'}
    write_json(args.output/'full.json',full)
    print('Full-frame sequence complete',flush=True)
    crop = run(Adapter(),args.root/baseline['sessionId'],full,[.25,.30,.75,.80])
    write_json(args.output/'crop.json',crop)
    fusion = filter_supplemental(fuse(full,crop),.45)
    write_json(args.output/'fusion.json',fusion)
    print(json.dumps({'frames':len(fusion['frames']),'objects':fusion['objectCount'],
                      'fullSeconds':full['elapsedSeconds'],'cropSeconds':crop['elapsedSeconds']}),flush=True)


if __name__ == '__main__':
    main()
