"""Independent check: do fitted corridor boundaries sit on bright lane markings?

The corridor is fitted from YOLOP lane segmentation. This check uses a different,
model-free cue (bright, low-saturation pixels in the road area) and measures how far
each fitted boundary is from the nearest bright marking at the same row. It is weak
evidence on night/wet frames, so it is reported per frame, not as a pass/fail gate.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

ROWS = [round(0.55 + 0.01 * i, 2) for i in range(16)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    args = parser.parse_args()
    report = json.loads((args.dataset / 'corridor-v1' / 'corridor-v1.json').read_text(encoding='utf-8'))
    results = []
    for frame in report['frames']:
        if not frame['valid']:
            continue
        image = cv2.imread(str(args.dataset / (frame['sample'] + '.png')))
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        height, width = image.shape[:2]
        value, saturation = hsv[:, :, 2], hsv[:, :, 1]
        mask = (value > 170) & (saturation < 70)
        distances = {'left': [], 'right': []}
        for y in ROWS:
            row = int(round(y * height))
            xs = np.flatnonzero(mask[row]) / width
            if not len(xs):
                continue
            for side, line in (('left', frame['lines']['left']), ('right', frame['lines']['right'])):
                predicted = line['slope'] * y + line['intercept']
                near = xs[np.abs(xs - predicted) <= 0.06]
                if len(near):
                    distances[side].append(float(np.min(np.abs(near - predicted))))
        entry = {'sample': frame['sample'], 'widthAtWidthRow': frame['corridor']['widthAtWidthRow']}
        for side in ('left', 'right'):
            values = distances[side]
            entry[side] = {'rows': len(values),
                           'medianPx': round(float(np.median(values)) * width, 1) if values else None,
                           'within2px': round(float(np.mean([v <= 2 / width for v in values])), 3) if values else None}
        results.append(entry)
    medians = [entry[side]['medianPx'] for entry in results for side in ('left', 'right')
               if entry[side]['medianPx'] is not None]
    summary = {'frames': len(results),
               'medianBoundaryErrorPx': round(float(np.median(medians)), 1) if medians else None,
               'sidesWithin4px': sum(1 for entry in results for side in ('left', 'right')
                                     if entry[side]['medianPx'] is not None and entry[side]['medianPx'] <= 4),
               'sides': 2 * len(results)}
    (args.dataset / 'corridor-v1' / 'bright-check.json').write_text(
        json.dumps({'summary': summary, 'frames': results}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
