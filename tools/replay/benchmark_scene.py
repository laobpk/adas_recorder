"""Read-only benchmark of the existing separate lane/object/vehicle pipeline.

Measures PNG-to-predictions, not video decode, browser rendering or sign OCR.
Writes a new report only; compares predictions with frozen baseline outputs.
"""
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


class TimedSession:
    def __init__(self, session):
        self.session = session
        self.milliseconds = 0

    def __getattr__(self, name):
        return getattr(self.session, name)

    def run(self, *args, **kwargs):
        started = time.perf_counter()
        try:
            return self.session.run(*args, **kwargs)
        finally:
            self.milliseconds = (time.perf_counter() - started) * 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('Output exists; choose a new report path')
    project = Path(__file__).resolve().parents[2]
    source = project / 'reports/20261025_dual_sign_window/scan'
    base = project / 'reports/20261025_combined_scene'
    read = lambda p: json.loads(p.read_text(encoding='utf-8'))
    manifest = read(source / 'frames.json')
    general, vehicles = read(base / 'general.json'), read(base / 'vehicles.json')
    assert signature(project.parent / manifest['sessionId']) == manifest['sourceSignature']
    assert len(manifest['frames']) == len(general['frames']) == len(vehicles['frames'])
    started = time.perf_counter()
    engine, detector = Engine(), Detector()
    initialization = time.perf_counter() - started
    assert engine.model_info == general['modelSha256']
    assert detector.sha == vehicles['modelSha256']['yolop-640.onnx']
    engine.lanes = TimedSession(engine.lanes)
    engine.objects = TimedSession(engine.objects)
    detector.session = TimedSession(detector.session)
    model_io = {name: {'providers': session.get_providers(),
        'inputs': [{'name': x.name, 'shape': x.shape, 'type': x.type} for x in session.get_inputs()],
        'outputs': [{'name': x.name, 'shape': x.shape, 'type': x.type} for x in session.get_outputs()]}
        for name, session in [('yolop', engine.lanes), ('yolox', engine.objects)]}
    first = np.asarray(Image.open(source / manifest['frames'][0]['image']).convert('RGB'))
    engine.infer(first, general['params'])
    detector.infer(first, general['params']['threshold'])
    rows = []
    for entry, expected, expected_v in zip(manifest['frames'], general['frames'], vehicles['frames']):
        path = source / entry['image']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['imageSha256']
        start = time.perf_counter()
        with Image.open(path) as image:
            rgb = np.asarray(image.convert('RGB'))
        loaded = time.perf_counter()
        result = engine.infer(rgb, general['params'])
        result['time'] = entry['actualTime']
        vehicle_result = detector.infer(rgb, general['params']['threshold'])
        end = time.perf_counter()
        assert result == expected, 'General predictions changed'
        assert result['time'] == expected_v['time']
        assert vehicle_result == expected_v['objects'], 'Vehicle predictions changed'
        stages = {'yolopLaneMs': engine.lanes.milliseconds,
                  'yoloxMs': engine.objects.milliseconds,
                  'yolopVehicleMs': detector.session.milliseconds}
        rows.append(dict(time=entry['actualTime'], imageSha256=entry['imageSha256'],
            pngReadMs=(loaded-start)*1000, totalMs=(end-start)*1000,
            preprocessPostprocessMs=(end-loaded)*1000-sum(stages.values()), **stages))
    assert signature(project.parent / manifest['sessionId']) == manifest['sourceSignature']
    metrics = {}
    for name in rows[0]:
        if name.endswith('Ms'):
            values = [r[name] for r in rows]
            metrics[name] = dict(mean=float(np.mean(values)), p50=float(np.percentile(values,50)),
                                 p95=float(np.percentile(values,95)))
    write_json(args.output, dict(schemaVersion=1, sessionId=manifest['sessionId'],
        sourceManifestSha256=hashlib.sha256((source/'frames.json').read_bytes()).hexdigest(),
        baselineHashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (base/'general.json', base/'vehicles.json')},
        environment=dict(python=platform.python_version(), platform=platform.platform(),
                         processor=platform.processor(), onnxruntime=ort.__version__),
        modelSha256=engine.model_info, modelIO=model_io, initializationSeconds=initialization,
        warmupFrames=1, measuredFrames=len(rows), exactBaselineMatch=True, metrics=metrics,
        sampleThroughputFps=1000/metrics['totalMs']['mean'],
        scope='Warm PNG read + preprocessing + three model calls + postprocessing; excludes hashes, comparisons, video decode, signs, UI, serialization',
        peakMemoryBytes=None, peakGpuMemoryBytes=None, rows=rows))
    print(json.dumps({'frames':len(rows), 'exactBaselineMatch':True, 'metrics':metrics}))


if __name__ == '__main__':
    main()
