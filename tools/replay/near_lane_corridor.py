"""Near-field ego corridor v1: per-row lane runs, two-pass tracking, line fit.

The existing boundary_pair rule is built for mid-image local relations and returns
nothing for most vehicle contact rows, so this estimator works on the raw lane mask
rows instead: it seeds the two lane runs nearest the image centre, tracks them row
by row, fits one line per side and evaluates the fitted boundaries at the vehicle
contact row.

The lane mask is observed mostly between y=0.45 and y=0.72; below that the lane
lines leave the frame or sit behind the hood, so this is a fitted corridor, not a
per-row observation. It is a prototype, not a verified ego lane.
"""
import math
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from perception import Engine, letterbox

BAND = (0.45, 0.78)
SEED_ROWS = (0.55, 0.60, 0.65, 0.70)
WIDTH_ROW = 0.65
MIN_SUPPORT = 8
MAX_RESIDUAL = 0.02
WIDTH_RANGE = (0.12, 0.80)


def row_runs(mask, transform, y_norm, width, height):
    scale, left, top, w, h = transform
    row_index = int(round(top + y_norm * height * scale))
    if row_index < top or row_index >= top + h:
        return []
    row = mask[row_index, left:left + w]
    runs, start = [], None
    for index, value in enumerate(row):
        if value and start is None:
            start = index
        elif not value and start is not None:
            runs.append((start, index))
            start = None
    if start is not None:
        runs.append((start, len(row)))
    result = []
    for a, b in runs:
        x1, x2 = a / scale / width, b / scale / width
        if 0.0005 <= x2 - x1 <= 0.08:
            result.append((x1, x2, (x1 + x2) / 2))
    return result


def fit(points):
    if len(points) < MIN_SUPPORT:
        return None
    ys = np.array([p[0] for p in points])
    xs = np.array([p[1] for p in points])
    slope, intercept = np.polyfit(ys, xs, 1)
    residual = float(np.sqrt(np.mean((xs - (slope * ys + intercept)) ** 2)))
    if residual > MAX_RESIDUAL:
        return None
    return {'slope': float(slope), 'intercept': float(intercept), 'support': len(points),
            'residual': round(residual, 4), 'yMin': float(ys.min()), 'yMax': float(ys.max())}


def track(runs_by_row, seed, tolerance):
    points = []
    line = None
    for y in sorted(runs_by_row):
        runs = runs_by_row[y]
        if not runs:
            continue
        predicted = seed if line is None else line['slope'] * y + line['intercept']
        best = min(runs, key=lambda run: abs(run[2] - predicted))
        if abs(best[2] - predicted) <= tolerance:
            points.append((y, best[2]))
        if len(points) >= MIN_SUPPORT and len(points) % 4 == 0:
            line = fit(points)
    return points, fit(points)


def build(runs_by_row):
    for seed_row in SEED_ROWS:
        seeds = runs_by_row.get(seed_row, [])
        left_seed = max((run for run in seeds if run[2] < 0.5), key=lambda run: run[2], default=None)
        right_seed = min((run for run in seeds if run[2] > 0.5), key=lambda run: run[2], default=None)
        if not left_seed or not right_seed or not 0.10 <= right_seed[2] - left_seed[2] <= 0.60:
            continue
        _, left_line = track(runs_by_row, left_seed[2], 0.03)
        _, right_line = track(runs_by_row, right_seed[2], 0.03)
        if not left_line or not right_line:
            continue
        _, left_line = track(runs_by_row, left_line['slope'] * seed_row + left_line['intercept'], 0.025)
        _, right_line = track(runs_by_row, right_line['slope'] * seed_row + right_line['intercept'], 0.025)
        if not left_line or not right_line:
            continue
        if left_line['support'] < MIN_SUPPORT or right_line['support'] < MIN_SUPPORT:
            continue
        left = left_line['slope'] * WIDTH_ROW + left_line['intercept']
        right = right_line['slope'] * WIDTH_ROW + right_line['intercept']
        if not WIDTH_RANGE[0] <= right - left <= WIDTH_RANGE[1]:
            continue
        return {'left': left_line, 'right': right_line, 'seedRow': seed_row,
                'leftAtWidthRow': round(left, 4), 'rightAtWidthRow': round(right, 4),
                'widthAtWidthRow': round(right - left, 4),
                'rowCoverage': round(len([y for y in runs_by_row if runs_by_row[y]]) / len(runs_by_row), 3)}
    return None


def relation(box, corridor):
    """Image-space fitted-pair relation only, inside both observed supports."""
    from evaluate_vehicles import box_valid
    if not box_valid(box):
        raise ValueError('Normalized valid box required')
    if not corridor:
        return 'unknown'
    y = box[3]
    if not BAND[0] <= y <= BAND[1]:
        return 'unknown'
    bounds=[]
    for side in ('left', 'right'):
        line=corridor.get(side)
        if not isinstance(line, dict): return 'unknown'
        values=[line.get(k) for k in ('slope','intercept','yMin','yMax')]
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
            return 'unknown'
        if not line['yMin'] <= y <= line['yMax']: return 'unknown'
        bounds.append(line['slope'] * y + line['intercept'])
    left,right=bounds
    if not 0 <= left < right <= 1: return 'unknown'
    centre = (box[0] + box[2]) / 2
    if left <= centre <= right:
        return 'inside'
    return 'left' if centre < left else 'right'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--overlays', type=int, default=6)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    engine = Engine()
    rows = [round(BAND[0] + 0.005 * i, 3) for i in range(int((BAND[1] - BAND[0]) / 0.005) + 1)]

    summary = {'frames': 0, 'valid': 0, 'nearTruth': 0, 'classified': 0, 'inside': 0, 'noCorridor': 0, 'unknownRelation': 0}
    details, overlays = [], []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        image = Image.open(args.dataset.parent / (sample['id'] + '.png')).convert('RGB')
        rgb = np.asarray(image)
        lane_input, transform = letterbox(rgb, True)
        lane_input = ((lane_input / 255 - np.array([.485, .456, .406], dtype=np.float32)) /
                      np.array([.229, .224, .225], dtype=np.float32))
        output = engine.lanes.run(['lane_line_seg'], {engine.lanes.get_inputs()[0].name: lane_input.transpose(2, 0, 1)[None]})[0][0]
        mask = output[1] > output[0]
        runs_by_row = {y: row_runs(mask, transform, y, image.width, image.height) for y in rows}
        corridor = build(runs_by_row)
        summary['frames'] += 1
        summary['valid'] += bool(corridor)
        entry = {'sample': sample['id'], 'valid': bool(corridor),
                 'corridor': None if not corridor else {k: corridor[k] for k in
                                                        ('leftAtWidthRow', 'rightAtWidthRow', 'widthAtWidthRow',
                                                         'seedRow', 'rowCoverage')},
                 'lines': None if not corridor else {'left': corridor['left'], 'right': corridor['right']},
                 'vehicles': []}
        for obj in sample['objects']:
            if (obj['box'][3] - obj['box'][1]) * 720 < 40:
                continue
            summary['nearTruth'] += 1
            if not corridor:
                summary['noCorridor'] += 1
                continue
            rel = relation(obj['box'], corridor)
            if rel == 'unknown':
                summary['unknownRelation'] += 1
            else:
                summary['classified'] += 1
            summary['inside'] += rel == 'inside'
            entry['vehicles'].append({'relation': rel, 'bottom': round(obj['box'][3], 3)})
        details.append(entry)
        if corridor and len(overlays) < args.overlays:
            draw = ImageDraw.Draw(image)
            for y in rows:
                left = (corridor['left']['slope'] * y + corridor['left']['intercept']) * image.width
                right = (corridor['right']['slope'] * y + corridor['right']['intercept']) * image.width
                draw.point((left, y * image.height), fill=(0, 255, 200))
                draw.point((right, y * image.height), fill=(0, 255, 200))
            for obj in sample['objects']:
                if (obj['box'][3] - obj['box'][1]) * 720 < 40:
                    continue
                box = obj['box']
                colour = (255, 210, 0) if relation(box, corridor) == 'inside' else (150, 150, 150)
                draw.rectangle([box[0] * image.width, box[1] * image.height,
                                box[2] * image.width, box[3] * image.height], outline=colour, width=3)
            overlays.append(image.resize((640, 360)))
    report = {'band': BAND, 'seedRows': SEED_ROWS, 'widthRow': WIDTH_ROW,
              'minSupport': MIN_SUPPORT, 'maxResidual': MAX_RESIDUAL, 'widthRange': WIDTH_RANGE,
              'summary': summary, 'frames': details}
    (args.output / 'corridor-v1.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    if overlays:
        canvas = Image.new('RGB', (640 * 2, 360 * ((len(overlays) + 1) // 2)), '#111')
        for index, tile in enumerate(overlays):
            canvas.paste(tile, ((index % 2) * 640, (index // 2) * 360))
        canvas.save(args.output / 'corridor-v1.jpg', quality=88)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
