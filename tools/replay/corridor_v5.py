"""Corridor v5: detect white lane paint with a top-hat filter inside the road area.

The lane head fires on road edges and misses dashed dividers, so v3/v4 could not fix
the right boundary. v5 replaces the candidate source with a model-free white-paint
detector: morphological top-hat on the value channel (thin bright structures), low
saturation, restricted to the road rows, then the v3 width-prior selection.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from corridor_v3 import BAND, ROWS, build
from corridor_v4 import merge, runs_from_row
from perception import Engine, letterbox

TOPHAT = 30
MIN_VALUE = 90
MAX_SATURATION = 90


def white_mask(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    value = hsv[:, :, 2]
    saturation = hsv[:, :, 1]
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))
    tophat = cv2.morphologyEx(value, cv2.MORPH_TOPHAT, kernel)
    return (tophat > TOPHAT) & (value > MIN_VALUE) & (saturation < MAX_SATURATION)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads((args.dataset / 'annotations.json').read_text(encoding='utf-8'))
    engine = Engine()
    summary = {'frames': 0, 'accepted': 0}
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
        lane_mask = output[1] > output[0]
        paint = white_mask(rgb)
        runs_by_row = {}
        for y in ROWS:
            scale, left, top, w, h = transform
            lane_runs = []
            row_index = int(round(top + y * image.height * scale))
            if top <= row_index < top + h:
                lane_runs = [(a / scale / image.width, b / scale / image.width, c / scale / image.width)
                             for a, b, c in runs_from_row(lane_mask[row_index, left:left + w], w)]
            row_y = int(round(y * image.height))
            paint_runs = runs_from_row(paint[row_y], image.width) if 0 <= row_y < image.height else []
            runs_by_row[y] = merge(lane_runs, paint_runs)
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
    (args.output / 'corridor-v5.json').write_text(
        json.dumps({'band': BAND, 'tophat': TOPHAT, 'summary': summary, 'samples': rows},
                   ensure_ascii=False, indent=2), encoding='utf-8')
    if tiles:
        canvas = Image.new('RGB', (640 * 2, 360 * ((len(tiles) + 1) // 2)), '#111')
        for index, tile in enumerate(tiles):
            canvas.paste(tile, ((index % 2) * 640, (index // 2) * 360))
        canvas.save(args.output / 'corridor-v5.jpg', quality=88)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
