"""Temporal lane-pair probe: does 2-of-5 frame agreement make ego-lane evidence usable?

Single-frame boundary pairs were available for only 10 of 67 near vehicles because
lane segments are broken at many contact rows. This probe keeps the same strict pair
rule (no relaxed thresholds) but requires agreement across five frames around the
sample, which is the same "continuous evidence" rule the project uses elsewhere.
"""
import argparse
import json
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw

import lane_relation
from perception import Engine, lane_polygons, letterbox

WINDOW = [-0.133, -0.067, 0.0, 0.067, 0.133]
PARAMS = {'roiTop': .35, 'roiBottom': .88}
NEAR = 40


def lane_polygons_at(engine, rgb):
    lane_input, transform = letterbox(rgb, True)
    lane_input = ((lane_input / 255 - np.array([.485, .456, .406], dtype=np.float32)) /
                  np.array([.229, .224, .225], dtype=np.float32))
    result = engine.lanes.run(['lane_line_seg'], {engine.lanes.get_inputs()[0].name: lane_input.transpose(2, 0, 1)[None]})[0]
    polygons, coverage = lane_polygons(result, transform, PARAMS['roiTop'], PARAMS['roiBottom'])
    return polygons, coverage


def frames_around(root, sample):
    folder = root / sample['sessionId']
    container = av.open(str(folder / 'camera.mp4'))
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    target = sample['time']
    frames = []
    for offset in WINDOW:
        when = target + offset
        container.seek(max(0, int((when - 0.20) / time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            stamp = float(frame.pts * time_base)
            if abs(stamp - when) < delta:
                best, delta = frame, abs(stamp - when)
            if stamp > when + 0.15:
                break
        frames.append(best.to_ndarray(format='rgb24'))
    container.close()
    return frames


def agree(pairs):
    if len(pairs) < 2:
        return None
    lefts = sorted(p['left'] for p in pairs)
    rights = sorted(p['right'] for p in pairs)
    median_left = lefts[len(lefts) // 2]
    median_right = rights[len(rights) // 2]
    support = sum(1 for p in pairs if abs(p['left'] - median_left) <= .02 and abs(p['right'] - median_right) <= .02)
    if support < 2:
        return None
    return {'left': median_left, 'right': median_right, 'support': support, 'frames': len(pairs)}


def relation(box, pair):
    a, c = box[0], box[2]
    lo, hi = a + .2 * (c - a), c - .2 * (c - a)
    if lo >= pair['left'] and hi <= pair['right']:
        return 'inside'
    if hi < pair['left']:
        return 'left'
    if lo > pair['right']:
        return 'right'
    return 'crosses'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    engine = Engine()

    summary = {'nearTruth': 0, 'single': 0, 'temporal': 0, 'temporalInside': 0, 'frames': 0}
    rows = []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        truth = [obj for obj in sample['objects'] if (obj['box'][3] - obj['box'][1]) * 720 >= NEAR]
        if not truth:
            continue
        summary['frames'] += 1
        frames = frames_around(args.root, sample)
        polygons_per_frame = [lane_polygons_at(engine, rgb)[0] for rgb in frames]
        row = {'sample': sample['id'], 'vehicles': []}
        for obj in truth:
            summary['nearTruth'] += 1
            y = obj['box'][3]
            single = lane_relation.boundary_pair(polygons_per_frame[2], y)
            summary['single'] += bool(single)
            pairs = [p for p in (lane_relation.boundary_pair(polygons, y) for polygons in polygons_per_frame) if p]
            merged = agree(pairs)
            summary['temporal'] += bool(merged)
            rel = None
            if merged:
                rel = relation(obj['box'], merged)
                summary['temporalInside'] += rel == 'inside'
            row['vehicles'].append({'y': round(y, 3), 'single': bool(single), 'temporal': bool(merged),
                                    'relation': rel})
        rows.append(row)
    result = {'window': WINDOW, 'nearHeightPx': NEAR, 'summary': summary, 'frames': rows,
              'rule': 'strict single-frame boundary pair; 2-of-5 agreement with 0.02 tolerance; no relaxed thresholds'}
    (args.output / 'lane-temporal-probe.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
