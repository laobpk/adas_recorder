"""Corridor v4: union the YOLOP lane mask with a classical bright-marking mask.

On 1103am-04 the lane head fires on the road edge lines but not on the dashed lane
divider the reviewer drew, so no candidate selection could recover the right
boundary. This adds a model-free bright/low-saturation mask (white paint) to the
candidate runs and reuses the v3 width-prior selection.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from corridor_v3 import BAND, ROWS, build
from perception import Engine, letterbox

BRIGHT_V = 150
BRIGHT_S = 80


def runs_from_row(row, width, min_width=0.0015, max_width=0.06):
    runs, start = [], None
    for index, value in enumerate(row):
        if value and start is None:
            start = index
        elif not value and start is not None:
            runs.append((start / width, index / width, (start + index) / 2 / width))
            start = None
    if start is not None:
        runs.append((start / width, len(row) / width, (start + len(row)) / 2 / width))
    return [run for run in runs if min_width <= run[1] - run[0] <= max_width]


def merge(left_runs, right_runs):
    merged = []
    for a, b, _ in sorted(left_runs + right_runs):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return [(a, b, (a + b) / 2) for a, b in merged]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--render', default=None)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads((args.dataset / 'annotations.json').read_text(encoding='utf-8'))
    engine = Engine()
    summary = {'frames': 0, 'accepted': 0, 'brightFrame': None}
    rows, tiles = [], []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        image = Image.open(args.dataset / (sample['id'] + '.png')).convert('RGB')
        rgb = np.asarray(image)
        lane_input, transform = letterbox(rgb, True)
        lane_input = ((lane_input / 255 - np.array([.485, .456, .406], dtype=np.float32)) /
                      np.array([.229, .224, .225], dtype=np.float32))
        output = engine.lanes.run(['lane_line_seg'], {engine.lanes.get_inputs()[0].name: lane_input.transpose(2, 0, 1)[None]})[0][0]
        mask = output[1] > output[0]
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        bright = (hsv[:, :, 2] > BRIGHT_V) & (hsv[:, :, 1] < BRIGHT_S)
        runs_by_row = {}
        for y in ROWS:
            lane_runs = []
            scale, left, top, w, h = transform
            row_index = int(round(top + y * image.height * scale))
            if top <= row_index < top + h:
                row = mask[row_index, left:left + w]
                lane_runs = runs_from_row(row, w)
                lane_runs = [(a / scale / image.width, b / scale / image.width, c / scale / image.width)
                             for a, b, c in lane_runs]
            row_y = int(round(y * image.height))
            bright_runs = runs_from_row(bright[row_y], image.width) if 0 <= row_y < image.height else []
            runs_by_row[y] = merge(lane_runs, bright_runs)
        result = build(runs_by_row)
        summary['frames'] += 1
        summary['accepted'] += bool(result)
        rows.append({'sample': sample['id'], 'accepted': bool(result),
                     'lines': None if not result else {'left': result['left'], 'right': result['right']},
                     'width62': None if not result else result['width62'],
                     'ratio': None if not result else result['ratio']})
        if result and len(tiles) < 6:
            draw = ImageDraw.Draw(image)
            for step in range(450, 721, 5):
                y = step / 1000
                left = (result['left']['slope'] * y + result['left']['intercept']) * image.width
                right = (result['right']['slope'] * y + result['right']['intercept']) * image.width
                draw.ellipse((left - 3, y * image.height - 3, left + 3, y * image.height + 3), fill=(0, 255, 200))
                draw.ellipse((right - 3, y * image.height - 3, right + 3, y * image.height + 3), fill=(0, 255, 200))
            tiles.append(image.resize((640, 360)))
    (args.output / 'corridor-v4.json').write_text(
        json.dumps({'band': BAND, 'brightV': BRIGHT_V, 'brightS': BRIGHT_S, 'summary': summary,
                    'samples': rows}, ensure_ascii=False, indent=2), encoding='utf-8')
    if tiles:
        canvas = Image.new('RGB', (640 * 2, 360 * ((len(tiles) + 1) // 2)), '#111')
        for index, tile in enumerate(tiles):
            canvas.paste(tile, ((index % 2) * 640, (index // 2) * 360))
        canvas.save(args.output / 'corridor-v4.jpg', quality=88)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
