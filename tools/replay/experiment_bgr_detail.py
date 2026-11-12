"""BGR small-target crop ablation on hash-verified development annotations."""
import argparse
import copy
import hashlib
import json
import uuid
from pathlib import Path

from audit_fusion_errors import filter_supplemental
from evaluate_vehicles import evaluate
from experiment_crop import crop_bounds, remap
from experiment_detector_models import Detector
from experiment_fusion import fuse
from perception import MODELS, signature, write_json


def main():
    import numpy as np
    from PIL import Image
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reports = args.root/'adas-recorder/reports'
    dataset_path = reports/'20261020_channel_order/annotation-snapshot.json'
    dataset = json.loads(dataset_path.read_text(encoding='utf-8'))
    detector = Detector(MODELS/'yolox.onnx')
    regions = {'center512': [.30,.40,.70,.70], 'center384': [.35,.40,.65,.70]}
    methods = {name: {} for name in ('previous', *regions)}
    for sid in ('20261016_073745', '20261016_181748'):
        full = json.loads((reports/f'20261020_channel_order/s_BGR-{sid}-full.json').read_text(encoding='utf-8'))
        if full['sourceSignature'] != signature(args.root/sid) or full['modelSha256']['yolox.onnx'] != detector.sha:
            raise ValueError('Source or model changed')
        methods['previous'][sid] = json.loads((reports/f'20261020_channel_order/s_BGR-{sid}-fusion.json').read_text(encoding='utf-8'))
        samples = [s for s in dataset['samples'] if s['sessionId'] == sid and s['status'] == 'confirmed']
        for name, roi in regions.items():
            crop = copy.deepcopy(full)
            bounds = crop_bounds(roi, *full['imageSize'])
            crop.update(id=str(uuid.uuid4()), parentRunId=full['id'], experiment={
                'kind': 'crop_only', 'roi': roi, 'pixelBounds': list(bounds), 'scope': 'annotated_frames_only'})
            for frame in crop['frames']:
                sample = next(s for s in samples if abs(s['time']-frame['time']) < 1e-6)
                path = reports/'20261018_vehicle_eval'/sample['image']
                if hashlib.sha256(path.read_bytes()).hexdigest() != sample['imageSha256']:
                    raise ValueError('Image changed')
                rgb = np.asarray(Image.open(path).convert('RGB'))
                if [rgb.shape[1], rgb.shape[0]] != full['imageSize']:
                    raise ValueError('Image size mismatch')
                x1,y1,x2,y2 = bounds
                frame['objects'] = remap(detector.infer(rgb[y1:y2,x1:x2], 'BGR', full['params']['threshold']), bounds, *full['imageSize'])
            crop['objectCount'] = sum(len(f['objects']) for f in crop['frames'])
            candidate = filter_supplemental(fuse(full, crop), .45)
            candidate['experiment']['scope'] = 'annotated_frames_only'
            methods[name][sid] = candidate
            write_json(args.output/f'{name}-{sid}.json', candidate)
    scores = {}
    for name, runs in methods.items():
        scores[name] = evaluate(dataset, runs)
        scores[name]['groups'] = {g: evaluate(dict(dataset, samples=[s for s in dataset['samples'] if s['id'].startswith(g)]), runs)
                                 for g in ('day', 'night')}
    write_json(args.output/'scores.json', {'methods': scores, 'regions': regions, 'modelSha256': detector.sha,
                'annotationSha256': hashlib.sha256(dataset_path.read_bytes()).hexdigest()})
    write_json(args.output/'annotation-snapshot.json', dataset)
    print(json.dumps({name: {k: s[k] for k in ('tp','fp','fn','groups')} for name,s in scores.items()}))


if __name__ == '__main__':
    main()
