"""Corridor truth metrics from the per-side human check.

"ok" means the fitted boundary matched the reviewer's ego lane; "drawn" carries the
two clicked points, so the estimator error can be measured in pixels. Frames flagged
as lane change are excluded from boundary accuracy but counted separately.
"""
import argparse
import json
import statistics
from pathlib import Path

WIDTH = 1280
HEIGHT = 720
ROWS = (0.62, 0.80)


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
    corridor = json.loads((args.dataset / 'corridor-v2' / 'corridor-v2.json').read_text(encoding='utf-8'))
    stored = json.loads((args.dataset / 'corridor-v2' / 'lane-check.json').read_text(encoding='utf-8'))['frames']

    rows, sides = [], {'ok': 0, 'drawn': 0, 'unsure': 0}
    lane_change = []
    errors = []
    for entry in corridor['samples']:
        if not entry.get('accepted'):
            continue
        record = stored.get(entry['sample'], {})
        if 'verdict' in record:  # legacy five-way entry
            record = {'left': {'verdict': 'ok' if record['verdict'] == 'correct' else 'unsure'},
                      'right': {'verdict': 'ok' if record['verdict'] == 'correct' else 'unsure'}}
        if record.get('laneChange'):
            lane_change.append(entry['sample'])
            continue
        row = {'sample': entry['sample'], 'sides': {}}
        for side in ('left', 'right'):
            value = record.get(side) or {'verdict': 'unsure'}
            sides[value['verdict']] += 1
            item = {'verdict': value['verdict']}
            if value['verdict'] == 'drawn':
                human = line_of(value['points'])
                fitted = entry['lines'][side]
                item['deltaPx'] = {str(row): round((at(fitted, row) - at(human, row)) * WIDTH, 1) for row in ROWS}
                item['slopeDiff'] = round(fitted['slope'] - human['slope'], 3)
                errors.extend(abs(at(fitted, row) - at(human, row)) * WIDTH for row in ROWS)
            row['sides'][side] = item
        rows.append(row)

    summary = {
        'frames': len(rows) + len(lane_change),
        'laneChangeFrames': lane_change,
        'sides': sides,
        'sidesJudged': sides['ok'] + sides['drawn'],
        'okRate': round(sides['ok'] / (sides['ok'] + sides['drawn']), 3) if sides['ok'] + sides['drawn'] else None,
        'drawnErrorPx': {
            'count': len(errors),
            'median': round(statistics.median(errors), 1) if errors else None,
            'max': round(max(errors), 1) if errors else None,
        },
        'note': ('"ok" is the reviewer judgement, not a measured value; drawn sides give the pixel error. '
                 'Lane-change frames are excluded from boundary accuracy.'),
    }
    print(json.dumps({'summary': summary, 'frames': rows}, ensure_ascii=False, indent=1))
    (args.dataset / 'corridor-v2' / 'truth-metrics.json').write_text(
        json.dumps({'summary': summary, 'frames': rows}, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
