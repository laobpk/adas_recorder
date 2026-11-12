"""Right boundary from the left boundary plus a perspective width model.

Calibration data is not here yet, so this measures how good the fallback can be and
which width constant the calibration should produce. The model is
right(y) = left(y) + k * (y - horizon), i.e. the ego-lane pixel width grows linearly
with the row, which is what a flat road does.
"""
import argparse
import json
import statistics
from pathlib import Path

WIDTH = 1280
ROWS = (0.62, 0.80)
HORIZON = 0.445


def line_of(points):
    (x1, y1), (x2, y2) = points
    slope = (x2 - x1) / (y2 - y1)
    return {'slope': slope, 'intercept': x1 - slope * y1}


def at(line, y):
    return line['slope'] * y + line['intercept']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    args = parser.parse_args()
    truth = json.loads((args.dataset / 'corridor-v2' / 'lane-check.json').read_text(encoding='utf-8'))['frames']
    runs = json.loads((args.dataset / 'corridor-v2' / 'corridor-v2.json').read_text(encoding='utf-8'))['samples']
    by_id = {entry['sample']: entry for entry in runs}

    cases = []
    for sample, record in truth.items():
        if record.get('laneChange'):
            continue
        right = record.get('right') or {}
        if right.get('verdict') != 'drawn':
            continue
        entry = by_id.get(sample)
        if not entry or not entry.get('accepted'):
            continue
        left = record.get('left') or {}
        left_line = line_of(left['points']) if left.get('verdict') == 'drawn' else entry['lines']['left']
        cases.append({'sample': sample, 'left': left_line, 'humanRight': line_of(right['points'])})

    rows = []
    for step in range(140, 261):
        k = step / 100
        errors = []
        for case in cases:
            for y in ROWS:
                predicted = at(case['left'], y) + k * (y - HORIZON)
                errors.append(abs(predicted - at(case['humanRight'], y)) * WIDTH)
        rows.append({'k': k, 'medianPx': round(statistics.median(errors), 1),
                     'meanPx': round(statistics.mean(errors), 1), 'maxPx': round(max(errors), 1)})
    best = min(rows, key=lambda row: row['medianPx'])
    print(json.dumps({'cases': [case['sample'] for case in cases], 'best': best,
                      'top': sorted(rows, key=lambda row: row['medianPx'])[:5]}, ensure_ascii=False, indent=1))
    (args.dataset / 'left-anchor-width.json').write_text(
        json.dumps({'horizon': HORIZON, 'cases': [case['sample'] for case in cases],
                    'sweep': rows, 'best': best}, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
