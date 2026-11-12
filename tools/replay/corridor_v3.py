"""Corridor v3: choose the right boundary by lane-width perspective, not proximity.

v2 picked the right lane run nearest to the image centre, which on many frames was an
inner dashed line: the fitted right boundary sat 100-440 px inside the human one.
For a flat road the pixel width of the ego lane grows roughly linearly with the row
(y - horizon). v3 fits only inside the observed band (0.45-0.72), tracks every
candidate run on the right, and keeps the candidate whose width ratio
w(0.70)/w(0.62) matches that perspective growth.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from near_lane_corridor import MIN_SUPPORT, fit, row_runs, track
from perception import Engine, letterbox

BAND = (0.45, 0.72)
ROWS = [round(BAND[0] + 0.005 * i, 3) for i in range(int((BAND[1] - BAND[0]) / 0.005) + 1)]
SEED_ROWS = (0.55, 0.60, 0.65)
WIDTH62 = (0.20, 0.55)
WIDTH70 = (0.25, 0.70)
RATIO = (1.20, 1.80)
RATIO_TARGET = 1.47  # (0.70-0.45)/(0.62-0.45) on a flat road


def at(line, y):
    return line['slope'] * y + line['intercept']


def candidates(runs_by_row, seed_row, left_line):
    left = at(left_line, seed_row)
    seeds = [run for run in runs_by_row.get(seed_row, []) if run[2] > left + 0.10]
    out = []
    for seed in seeds:
        points, line = track(runs_by_row, seed[2], 0.03)
        if not line:
            continue
        if line['support'] < MIN_SUPPORT:
            continue
        w62 = at(line, 0.62) - at(left_line, 0.62)
        w70 = at(line, 0.70) - at(left_line, 0.70)
        if not (WIDTH62[0] <= w62 <= WIDTH62[1] and WIDTH70[0] <= w70 <= WIDTH70[1]):
            continue
        if w62 <= 0 or not (RATIO[0] <= w70 / w62 <= RATIO[1]):
            continue
        out.append({'line': line, 'width62': w62, 'width70': w70, 'ratio': w70 / w62,
                    'score': round(abs(w70 / w62 - RATIO_TARGET), 3)})
    return sorted(out, key=lambda item: item['score'])


def build(runs_by_row):
    for seed_row in SEED_ROWS:
        seeds = runs_by_row.get(seed_row, [])
        left_seed = max((run for run in seeds if run[2] < 0.5), key=lambda run: run[2], default=None)
        if not left_seed:
            continue
        _, left_line = track(runs_by_row, left_seed[2], 0.03)
        if not left_line or left_line['support'] < MIN_SUPPORT:
            continue
        right = candidates(runs_by_row, seed_row, left_line)
        if not right:
            continue
        best = right[0]
        return {'left': left_line, 'right': best['line'], 'seedRow': seed_row,
                'width62': round(best['width62'], 4), 'width70': round(best['width70'], 4),
                'ratio': round(best['ratio'], 3), 'rightCandidates': len(right)}
    return None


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
        mask = output[1] > output[0]
        runs = {y: row_runs(mask, transform, y, image.width, image.height) for y in ROWS}
        result = build(runs)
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
                left = at(result['left'], y) * image.width
                right = at(result['right'], y) * image.width
                draw.ellipse((left - 3, y * image.height - 3, left + 3, y * image.height + 3), fill=(0, 255, 200))
                draw.ellipse((right - 3, y * image.height - 3, right + 3, y * image.height + 3), fill=(0, 255, 200))
            tiles.append(image.resize((640, 360)))
    (args.output / 'corridor-v3.json').write_text(
        json.dumps({'band': BAND, 'rows': ROWS[0], 'ratioTarget': RATIO_TARGET, 'summary': summary,
                    'samples': rows}, ensure_ascii=False, indent=2), encoding='utf-8')
    if tiles:
        canvas = Image.new('RGB', (640 * 2, 360 * ((len(tiles) + 1) // 2)), '#111')
        for index, tile in enumerate(tiles):
            canvas.paste(tile, ((index % 2) * 640, (index // 2) * 360))
        canvas.save(args.output / 'corridor-v3.jpg', quality=88)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
