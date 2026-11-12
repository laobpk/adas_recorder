"""Fixed-ROI detector input ablation on exact, hash-verified annotated frames."""
import argparse
import copy
import hashlib
import json
import time
import uuid
from pathlib import Path

from audit_fusion_errors import filter_supplemental
from evaluate_vehicles import evaluate
from experiment_crop import crop_bounds, remap
from experiment_fusion import fuse
from perception import Engine, signature, write_json

REGIONS = {'center512': [.30, .40, .70, .70], 'center384': [.35, .40, .65, .70]}


def main():
    import numpy as np
    from PIL import Image
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    project = args.workspace/'adas-recorder'
    args.output.mkdir(parents=True, exist_ok=False)
    annotation_path = project/'reports/20261018_vehicle_eval/annotations.json'
    dataset = json.loads(annotation_path.read_text(encoding='utf-8'))
    write_json(args.output/'annotation-snapshot.json', dataset)
    engine = Engine()
    methods = {name: {} for name in ('baseline', 'previous045', *REGIONS)}
    timings = {}
    for scene in ('day', 'night'):
        old = json.loads((project/f'reports/20261018_crop/{scene}-fusion.json').read_text(encoding='utf-8'))
        sid = old['sessionId']
        baseline = json.loads((args.workspace/'.adas-analysis/perception'/sid/(old['parentRunId']+'.json')).read_text(encoding='utf-8'))
        if baseline['modelSha256'] != engine.model_info or signature(args.workspace/sid) != baseline['sourceSignature']:
            raise ValueError('Source or model changed')
        samples = [s for s in dataset['samples'] if s['sessionId'] == sid and s['status'] == 'confirmed']
        selected = copy.deepcopy(baseline)
        selected['frames'] = [copy.deepcopy(next(f for f in baseline['frames'] if abs(f['time']-s['time']) < 1e-6)) for s in samples]
        selected['processedFrames'] = len(samples)
        methods['baseline'][sid] = baseline
        methods['previous045'][sid] = filter_supplemental(old, .45)
        for name, roi in REGIONS.items():
            crop = copy.deepcopy(selected)
            bounds = crop_bounds(roi, *baseline['imageSize'])
            crop.update(id=str(uuid.uuid4()), parentRunId=baseline['id'], experiment={
                'kind': 'crop_only', 'roi': roi, 'pixelBounds': list(bounds), 'scope': 'annotated_frames_only'})
            begun = time.monotonic()
            for sample, frame in zip(samples, crop['frames']):
                path = project/'reports/20261018_vehicle_eval'/sample['image']
                if hashlib.sha256(path.read_bytes()).hexdigest() != sample['imageSha256']:
                    raise ValueError('Sample image changed')
                rgb = np.asarray(Image.open(path).convert('RGB'))
                if [rgb.shape[1], rgb.shape[0]] != baseline['imageSize']:
                    raise ValueError('Image dimensions differ')
                x1,y1,x2,y2 = bounds
                prediction = engine.infer(rgb[y1:y2,x1:x2], baseline['params'])
                frame['objects'] = remap(prediction['objects'], bounds, *baseline['imageSize'])
            elapsed = time.monotonic()-begun
            timings[f'{scene}-{name}'] = {'frames': len(samples), 'seconds': elapsed,
                                          'note': 'CPU crop inference includes existing lane pass; excludes cached full-frame inference and engine initialization'}
            crop['objectCount'] = sum(len(f['objects']) for f in crop['frames'])
            crop['elapsedSeconds'] = elapsed
            write_json(args.output/f'{scene}-{name}-crop.json', crop)
            candidate = filter_supplemental(fuse(selected, crop), .45)
            candidate['experiment']['scope'] = 'annotated_frames_only'
            methods[name][sid] = candidate
            write_json(args.output/f'{scene}-{name}-fusion.json', candidate)
            print(f'{scene} {name}: {len(samples)} frames in {elapsed:.2f}s', flush=True)
    scores = {name: evaluate(dataset, runs) for name, runs in methods.items()}
    for name, runs in methods.items():
        scores[name]['groups'] = {group: evaluate(dict(dataset, samples=[s for s in dataset['samples'] if s['id'].startswith(group)]), runs)
                                 for group in ('day','night')}
    write_json(args.output/'scores.json', {'annotationSha256': hashlib.sha256(annotation_path.read_bytes()).hexdigest(),
        'regions': REGIONS, 'methods': scores, 'timings': timings, 'modelSha256': engine.model_info})
    print(json.dumps({name: {k: score[k] for k in ('tp','fp','fn','precision','recall')} for name,score in scores.items()}, indent=2))


if __name__ == '__main__':
    main()
