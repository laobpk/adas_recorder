"""Temporal stability of corridor v1: do the fitted boundaries hold across +-0.13 s?

LANE-05 asked for stable assignment within +-0.3 s. Lane truth is not available yet,
so this measures self-consistency instead: five frames around each sample, corridor
fitted independently each time, boundary spread at y=0.65 and width spread.

A corridor that flickers between lanes fails here even without human labels.
"""
import argparse
import json
from pathlib import Path

import av
import numpy as np
from PIL import Image

from near_lane_corridor import BAND, SEED_ROWS, build, row_runs
from perception import Engine, letterbox

WINDOW = [-0.133, -0.067, 0.0, 0.067, 0.133]
ROWS = [round(BAND[0] + 0.005 * i, 3) for i in range(int((BAND[1] - BAND[0]) / 0.005) + 1)]


def frames_around(root, sample):
    folder = root / sample['sessionId']
    container = av.open(str(folder / 'camera.mp4'))
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    frames = []
    for offset in WINDOW:
        when = sample['time'] + offset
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


def corridor_of(engine, rgb):
    height, width = rgb.shape[:2]
    lane_input, transform = letterbox(rgb, True)
    lane_input = ((lane_input / 255 - np.array([.485, .456, .406], dtype=np.float32)) /
                  np.array([.229, .224, .225], dtype=np.float32))
    output = engine.lanes.run(['lane_line_seg'], {engine.lanes.get_inputs()[0].name: lane_input.transpose(2, 0, 1)[None]})[0][0]
    mask = output[1] > output[0]
    runs = {y: row_runs(mask, transform, y, width, height) for y in ROWS}
    return build(runs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    engine = Engine()
    summary = {'samples': 0, 'allValid': 0, 'stable': 0, 'stableOrFour': 0}
    rows = []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        corridors = [corridor_of(engine, rgb) for rgb in frames_around(args.root, sample)]
        summary['samples'] += 1
        valid = [c for c in corridors if c]
        entry = {'sample': sample['id'], 'validFrames': len(valid)}
        if len(valid) == len(corridors):
            summary['allValid'] += 1
        if valid:
            lefts = [c['left']['slope'] * 0.65 + c['left']['intercept'] for c in valid]
            rights = [c['right']['slope'] * 0.65 + c['right']['intercept'] for c in valid]
            widths = [r - l for l, r in zip(lefts, rights)]
            entry.update(leftSpread=round(max(lefts) - min(lefts), 4),
                         rightSpread=round(max(rights) - min(rights), 4),
                         widthSpread=round(max(widths) - min(widths), 4))
            stable = len(valid) >= 4 and entry['leftSpread'] <= .02 and entry['rightSpread'] <= .02
            entry['stable'] = stable
            summary['stable' if stable else 'unstable'] = summary.get('stable' if stable else 'unstable', 0) + 1
            if len(valid) == 4 and stable:
                summary['stableOrFour'] += 1
        else:
            entry['stable'] = False
        rows.append(entry)
    report = {'window': WINDOW, 'rows': ROWS[0], 'summary': summary, 'samples': rows,
              'rule': 'at least 4 of 5 frames valid and boundary spread <=0.02 at y=0.65'}
    (args.output / 'corridor-stability.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
