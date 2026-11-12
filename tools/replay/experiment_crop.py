"""Offline crop-only ablation; not a full-view replacement or fused detector."""
import argparse
import copy
import json
import math
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from perception import Engine, signature, write_json


def crop_bounds(roi, width, height):
    if (len(roi) != 4 or not all(math.isfinite(v) for v in roi) or
            not 0 <= roi[0] < roi[2] <= 1 or not 0 <= roi[1] < roi[3] <= 1):
        raise ValueError('Invalid normalized crop')
    bounds = tuple(round(v*s) for v, s in zip(roi, (width, height, width, height)))
    if bounds[2]-bounds[0] < 2 or bounds[3]-bounds[1] < 2:
        raise ValueError('Crop too small')
    return bounds


def remap(objects, bounds, width, height):
    left, top, right, bottom = bounds
    result = copy.deepcopy(objects)
    for obj in result:
        a, b, c, d = obj['box']
        obj['box'] = [round((left+a*(right-left))/width, 6),
                      round((top+b*(bottom-top))/height, 6),
                      round((left+c*(right-left))/width, 6),
                      round((top+d*(bottom-top))/height, 6)]
    return result


def run(engine, folder, baseline, roi):
    import av
    if baseline.get('postprocess') or baseline['status'] != 'complete':
        raise ValueError('Complete raw baseline required')
    if signature(folder) != baseline['sourceSignature'] or engine.model_info != baseline['modelSha256']:
        raise ValueError('Source or model changed')
    frames = baseline['frames']
    if not frames:
        raise ValueError('Empty baseline')
    result = copy.deepcopy(baseline)
    result.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(),
                  parentRunId=baseline['id'], frames=[],
                  experiment={'kind': 'crop_only', 'roi': roi,
                              'lanes': 'Copied unchanged from full-frame baseline',
                              'warning': 'Objects outside crop are not evaluated; not a production replacement'})
    begun = time.monotonic()
    with av.open(str(folder/'camera.mp4')) as container:
        stream = container.streams.video[0]
        zero = float((stream.start_time or 0)*stream.time_base)
        container.seek(int((frames[0]['time']+zero)/stream.time_base), stream=stream, backward=True)
        index = 0
        for decoded in container.decode(video=0):
            if decoded.pts is None:
                continue
            t = float(decoded.pts*decoded.time_base)-zero
            target = frames[index]['time']
            if t < target-1e-6:
                continue
            if abs(t-target) > 1e-6:
                raise ValueError('Exact baseline frame not found')
            bounds = crop_bounds(roi, decoded.width, decoded.height)
            x1, y1, x2, y2 = bounds
            rgb = decoded.to_ndarray(format='rgb24')
            prediction = engine.infer(rgb[y1:y2, x1:x2], baseline['params'])
            frame = copy.deepcopy(frames[index])
            frame['objects'] = remap(prediction['objects'], bounds, decoded.width, decoded.height)
            result['frames'].append(frame)
            result['experiment']['pixelBounds'] = list(bounds)
            index += 1
            if index == len(frames):
                break
        if index != len(frames):
            raise ValueError('Incomplete video decode')
    if signature(folder) != baseline['sourceSignature']:
        raise ValueError('Source changed during experiment')
    result.update(elapsedSeconds=round(time.monotonic()-begun, 2),
                  objectCount=sum(len(f['objects']) for f in result['frames']))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--roi', nargs=4, type=float, default=[.25, .30, .75, .80])
    args = parser.parse_args()
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    result = run(Engine(), args.root/baseline['sessionId'], baseline, args.roi)
    write_json(args.output, result)
    print(json.dumps({k: result[k] for k in ('id', 'objectCount', 'elapsedSeconds', 'experiment')}))


if __name__ == '__main__':
    main()
