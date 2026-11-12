"""Compare corridor runs against the human-drawn boundaries."""
import argparse
import json
from pathlib import Path

WIDTH = 1280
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
    truth = json.loads((args.dataset / 'corridor-v2' / 'lane-check.json').read_text(encoding='utf-8'))['frames']
    runs = {
        'v2': json.loads((args.dataset / 'corridor-v2' / 'corridor-v2.json').read_text(encoding='utf-8'))['samples'],
        'v3': json.loads((args.dataset / 'corridor-v3' / 'corridor-v3.json').read_text(encoding='utf-8'))['samples'],
    }
    results = {}
    for name, samples in runs.items():
        by_id = {s['sample']: s for s in samples}
        rows = []
        for sample, record in truth.items():
            if record.get('laneChange'):
                continue
            for side in ('left', 'right'):
                value = record.get(side) or {}
                if value.get('verdict') != 'drawn':
                    continue
                entry = by_id.get(sample)
                if not entry or not entry.get('accepted'):
                    rows.append({'sample': sample, 'side': side, 'accepted': False})
                    continue
                human = line_of(value['points'])
                fitted = entry['lines'][side]
                rows.append({'sample': sample, 'side': side, 'accepted': True,
                             'deltaPx': {str(row): round((at(fitted, row) - at(human, row)) * WIDTH, 1) for row in ROWS}})
        errors = [abs(value) for row in rows if row.get('accepted') for value in row['deltaPx'].values()]
        results[name] = {
            'drawnSides': len(rows),
            'acceptedDrawnSides': sum(1 for row in rows if row.get('accepted')),
            'medianAbsPx': round(sorted(errors)[len(errors) // 2], 1) if errors else None,
            'maxAbsPx': round(max(errors), 1) if errors else None,
            'rows': rows,
        }
    print(json.dumps({name: {k: v for k, v in data.items() if k != 'rows'} for name, data in results.items()}, indent=1))
    (args.dataset / 'corridor-compare-v2-v3.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
