"""Paired same-frame benchmark; exact frozen-output parity is required."""
import argparse
import hashlib
import json
import platform
import time
from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image
from perception import Engine, signature, write_json
from experiment_yolop_objects import Detector
from combine_vehicle_detectors import REPLACED_CLASSES
from shared_perception import SharedEngine


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    if args.output.exists():
        raise ValueError('Output exists')
    project = Path(__file__).resolve().parents[2]
    source = project/'reports/20261025_dual_sign_window/scan'
    base = project/'reports/20261025_combined_scene'
    read = lambda path: json.loads(path.read_text(encoding='utf-8'))
    manifest, frozen = read(source/'frames.json'), read(base/'combined.json')
    assert signature(project.parent/manifest['sessionId']) == manifest['sourceSignature']
    images = []
    for entry in manifest['frames']:
        path = source/entry['image']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['imageSha256']
        with Image.open(path) as image:
            images.append(np.asarray(image.convert('RGB')))
    assert len(images) == len(frozen['frames']) == 13
    engine, detector, shared = Engine(), Detector(), SharedEngine()
    assert engine.model_info == shared.model_info == frozen['modelSha256']
    assert detector.sha == engine.model_info['yolop-640.onnx']
    def separate(rgb):
        result = engine.infer(rgb, frozen['params'])
        vehicles = detector.infer(rgb, frozen['params']['threshold'])
        result['objects'] = [dict(o, detectorSource='yolop_vehicle') for o in vehicles] + [dict(o, detectorSource='yolox_nonvehicle') for o in result['objects'] if o['classId'] not in REPLACED_CLASSES]
        return result
    methods = {'separate':separate, 'shared':lambda rgb:shared.infer(rgb, frozen['params'])}
    for method in methods.values():
        method(images[0])
    rows = []
    for repeat in range(3):
        for i, (rgb, entry, expected) in enumerate(zip(images, manifest['frames'], frozen['frames'])):
            order = ['separate', 'shared'] if (repeat+i)%2 == 0 else ['shared', 'separate']
            row = dict(repeat=repeat, time=entry['actualTime'], order=order)
            for name in order:
                start = time.perf_counter()
                result = methods[name](rgb)
                row[name+'Ms'] = (time.perf_counter()-start)*1000
                result['time'] = entry['actualTime']
                assert result == expected, f'{name} differs at {i}'
            rows.append(row)
        print(f'Round {repeat+1}: exact parity', flush=True)
    metrics = {name:{'mean':float(np.mean(v)), 'p50':float(np.percentile(v,50)), 'p95':float(np.percentile(v,95))}
               for name in methods for v in [[r[name+'Ms'] for r in rows]]}
    assert signature(project.parent/manifest['sessionId']) == manifest['sourceSignature']
    report = dict(schemaVersion=1, sessionId=manifest['sessionId'], frames=13, repeats=3,
        exactFrozenParity=True, metricsMs=metrics, rows=rows,
        reductionPercent=100*(1-metrics['shared']['mean']/metrics['separate']['mean']),
        modelSha256=engine.model_info, inputManifestSha256=hashlib.sha256((source/'frames.json').read_bytes()).hexdigest(),
        baselineSha256=hashlib.sha256((base/'combined.json').read_bytes()).hexdigest(),
        environment=dict(python=platform.python_version(), onnxruntime=ort.__version__, platform=platform.platform(), providers=shared.lanes.get_providers()),
        scope='Preloaded RGB through postprocessing; alternating order; one warmup each; excludes decoding, disk IO, signs, UI and model loading; both engines resident',
        peakMemoryBytes=None)
    write_json(args.output, report)
    print(json.dumps({'metricsMs':metrics, 'reductionPercent':report['reductionPercent']}))


if __name__ == '__main__':
    main()
