"""Left-anchored corridor: right boundary from the left line plus a width constant.

The right lane line is often missing from the lane mask, so the fallback is
right(y) = left(y) + k * (y - horizon). `k` must come from calibration
(pixel width per row); until then this script accepts a value and reports the error
against the human-drawn right boundaries.
"""
import argparse
import json
import statistics
from pathlib import Path

WIDTH = 1280
ROWS = (0.62, 0.80)
HORIZON = 0.445


def at(line, y):
    return line['slope'] * y + line['intercept']


def corridor_from_left(left, k, horizon=HORIZON):
    right = {'slope': left['slope'] + k, 'intercept': left['intercept'] - k * horizon}
    return {'left': left, 'right': right}


def line_of(points):
    (x1, y1), (x2, y2) = points
    slope = (x2 - x1) / (y2 - y1)
    return {'slope': slope, 'intercept': x1 - slope * y1}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--k', type=float, default=1.88, help='pixel width per row, from calibration')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    runs = json.loads((args.dataset / 'corridor-v2' / 'corridor-v2.json').read_text(encoding='utf-8'))['samples']
    truth_path = args.dataset / 'corridor-v2' / 'lane-check.json'
    truth = json.loads(truth_path.read_text(encoding='utf-8'))['frames'] if truth_path.is_file() else {}

    samples, errors, cases = [], [], []
    for entry in runs:
        if not entry.get('accepted'):
            continue
        corridor = corridor_from_left(entry['lines']['left'], args.k)
        samples.append({'sample': entry['sample'], 'lines': corridor, 'width62': round(at(corridor['right'], 0.62) - at(corridor['left'], 0.62), 4)})
        record = truth.get(entry['sample'], {})
        right = record.get('right') or {}
        if record.get('laneChange') or right.get('verdict') != 'drawn':
            continue
        human = line_of(right['points'])
        for y in ROWS:
            errors.append(abs(at(corridor['right'], y) - at(human, y)) * WIDTH)
        cases.append(entry['sample'])
    summary = {'k': args.k, 'horizon': HORIZON, 'acceptedFrames': len(samples),
               'comparisonCases': cases,
               'drawnRightErrorPx': {'count': len(errors),
                                     'median': round(statistics.median(errors), 1) if errors else None,
                                     'max': round(max(errors), 1) if errors else None},
               'note': 'k fitted on this same set is in-sample; calibrated k must be validated on new frames'}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.output:
        args.output.write_text(json.dumps({'summary': summary, 'samples': samples}, ensure_ascii=False, indent=2),
                               encoding='utf-8')


if __name__ == '__main__':
    main()
