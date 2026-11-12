"""Strict parser for the phone laneRows field (15 sampled rows of lane runs).

The phone writes `laneRows` per analysis: a list of {y, runs:[[x1,x2], ...]} in
normalized camera coordinates. Empty rows are legal (no lane pixels); malformed
values are not. This parser exists so PC-side code never trusts the field blindly.
"""
import json
import math

MAX_ROWS = 15
MAX_RUNS = 32


def parse(record):
    if not isinstance(record, dict):
        raise ValueError('record must be an object')
    rows = record.get('laneRows')
    if 'laneRows' not in record:
        return {'present': False, 'rows': [], 'runs': 0, 'empty': True}
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError('laneRows must be a list of at most 9 rows')
    clean = []
    total = 0
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError('laneRows item must be an object')
        y = item.get('y')
        if type(y) not in (int, float) or not math.isfinite(y) or not 0 <= y <= 1:
            raise ValueError('laneRows y out of range')
        if clean and y <= clean[-1]['y']:
            raise ValueError('laneRows y must be strictly increasing')
        runs = item.get('runs')
        if not isinstance(runs, list) or len(runs) > MAX_RUNS:
            raise ValueError('laneRows runs invalid')
        clean_runs = []
        for run in runs:
            if not isinstance(run, list) or len(run) != 2:
                raise ValueError('laneRows run must be [x1, x2]')
            x1, x2 = run
            for value in (x1, x2):
                if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError('laneRows x out of range')
            if not x1 < x2:
                raise ValueError('laneRows run must satisfy x1 < x2')
            if clean_runs and x1 <= clean_runs[-1][1]:
                raise ValueError('laneRows runs must be ordered and disjoint')
            clean_runs.append([float(x1), float(x2)])
        total += len(clean_runs)
        clean.append({'y': float(y), 'runs': clean_runs})
    return {'present': True, 'rows': clean, 'runs': total,
            'empty': not any(row['runs'] for row in clean)}


def summarize(folder):
    path = folder / 'perception.jsonl'
    if not path.is_file():
        raise ValueError('perception.jsonl missing')
    records = rows = non_empty = runs = invalid = 0
    missing = empty = invalid_records = 0
    issues = []
    for line_number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        try:
            record = json.loads(line)
        except ValueError:
            invalid += 1
            continue
        if not isinstance(record, dict) or 'vehicleBoxes' not in record:
            continue
        records += 1
        try:
            parsed = parse(record)
        except ValueError as error:
            invalid_records += 1
            issues.append({'line': line_number, 'reason': str(error)})
            continue
        missing += not parsed['present']
        empty += parsed['present'] and parsed['empty']
        rows += len(parsed['rows'])
        runs += parsed['runs']
        non_empty += 0 if parsed['empty'] else 1
    return {'records': records, 'laneRowsTotal': rows, 'laneRunsTotal': runs,
            'recordsWithLaneRuns': non_empty, 'invalidLines': invalid,
            'recordsMissingLaneRows': missing, 'recordsWithEmptyLaneRows': empty,
            'invalidLaneRecords': invalid_records, 'issues': issues,
            'scope': 'Log structure and presence only; not lane accuracy or ego-lane validity'}


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.session), indent=1))


if __name__ == '__main__':
    main()
