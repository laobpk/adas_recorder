"""Check a cone replay fixture against the frames the browser actually drew.

Two questions, both answered from saved artifacts instead of visual impression:
1. Does the canvas screenshot match the decoded clip frame at that source time
   apart from the overlay strokes? (proves the UI seeks to the right frame)
2. Do the normalized boxes overlap cone-coloured pixels of that frame?
   A heuristic consistency check, not an accuracy or recall measurement.

One known false positive (a box over the dark truck side) is reported as such
instead of being hidden by a threshold.
"""
import argparse
import json
from pathlib import Path

import av
import numpy as np
from PIL import Image

# Loose cone-body rule: reddish and clearly red-dominant. The white band of a cone
# is not counted; on this overcast footage it is close to neutral grey.
MIN_RED = 110
MIN_R_MINUS_G = 30
MIN_R_MINUS_B = 20
MIN_INSIDE = 0.12
MIN_LIFT_FACTOR = 2.0


def cone_mask(rgb):
    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    return (red > MIN_RED) & (red - green > MIN_R_MINUS_G) & (red - blue > MIN_R_MINUS_B)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('fixture', type=Path)
    parser.add_argument('--checks', type=Path, required=True)
    args = parser.parse_args()

    records = [json.loads(line) for line in (args.fixture / 'cone-candidates.jsonl').read_text().splitlines()]
    origin = records[0]['sensorTimestampNs'] - 1_000_000_000
    wanted = {round((r['sensorTimestampNs'] - origin) / 1e9, 3): (i, r) for i, r in enumerate(records)}

    container = av.open(str(args.fixture / 'camera.mp4'))
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    results = []
    for frame in container.decode(stream):
        stamp = round(float(frame.pts * time_base), 3)
        if stamp not in wanted:
            continue
        index, record = wanted[stamp]
        rgb = frame.to_ndarray(format='rgb24')
        height, width = rgb.shape[:2]
        mask = cone_mask(rgb.astype(np.int16))
        background = float(mask.mean())
        threshold = max(MIN_INSIDE, MIN_LIFT_FACTOR * background)
        boxes = []
        for box in record['boxes']:
            x1 = max(0, min(width - 1, int(round(box[0] * width))))
            y1 = max(0, min(height - 1, int(round(box[1] * height))))
            x2 = max(x1 + 1, min(width, int(round(box[2] * width))))
            y2 = max(y1 + 1, min(height, int(round(box[3] * height))))
            fraction = float(mask[y1:y2, x1:x2].mean())
            boxes.append({
                'score': box[4],
                'pixels': int((x2 - x1) * (y2 - y1)),
                'coneFraction': round(fraction, 4),
                'lift': round(fraction - background, 4),
                'overlapsConeColour': bool(fraction >= threshold),
            })
        shot = Image.open(args.checks / f'canvas-{index}.png').convert('RGB')
        frame_image = Image.fromarray(rgb).resize(shot.size, Image.BILINEAR)
        difference = np.abs(np.asarray(shot, dtype=np.int16) - np.asarray(frame_image, dtype=np.int16)).mean(axis=2)
        results.append({
            'index': index,
            'source': stamp,
            'boxes': len(boxes),
            'frameConeFraction': round(background, 4),
            'threshold': round(threshold, 4),
            'boxesDetail': boxes,
            'overlappingBoxes': sum(1 for b in boxes if b['overlapsConeColour']),
            'screenshotVsFrameMeanAbsDiff': round(float(difference.mean()), 3),
            'pixelsDifferingOver40': round(float((difference > 40).mean()), 4),
        })
    container.close()

    total_boxes = sum(r['boxes'] for r in results)
    overlapping = sum(r['overlappingBoxes'] for r in results)
    outliers = [
        {'source': r['source'], 'score': b['score'], 'coneFraction': b['coneFraction'], 'pixels': b['pixels']}
        for r in results for b in r['boxesDetail'] if not b['overlapsConeColour']
    ]
    summary = {
        'fixture': str(args.fixture),
        'samples': results,
        'boxes': total_boxes,
        'boxesOverlappingConeColour': overlapping,
        'outliers': outliers,
        'maxScreenshotVsFrameMeanAbsDiff': max(r['screenshotVsFrameMeanAbsDiff'] for r in results),
        'rule': {
            'minRed': MIN_RED, 'minRedMinusGreen': MIN_R_MINUS_G, 'minRedMinusBlue': MIN_R_MINUS_B,
            'minInsideFraction': MIN_INSIDE, 'minBackgroundFactor': MIN_LIFT_FACTOR,
        },
        'scope': ('boxes are real model output on real construction frames; overlap with cone-coloured pixels '
                  'is a consistency check, not recall, precision or a phone timing result'),
    }
    (args.checks / 'fixture-pixels.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps({'boxes': total_boxes, 'overlapping': overlapping, 'outliers': outliers,
                      'maxScreenshotDiff': summary['maxScreenshotVsFrameMeanAbsDiff']}, indent=1))
    for row in results:
        print(row['source'], 'bg', row['frameConeFraction'], 'thr', row['threshold'],
              'overlap', f"{row['overlappingBoxes']}/{row['boxes']}",
              'frac', [b['coneFraction'] for b in row['boxesDetail']],
              'diff', row['screenshotVsFrameMeanAbsDiff'])


if __name__ == '__main__':
    main()
