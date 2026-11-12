"""Score the boxes the phone actually saved against confirmed exhaustive frames.

Unlike evaluate_vehicles.py this does not run any model on the PC: each confirmed
sample is joined to the phone observation with the same sensorTimestampNs, so the
numbers describe the phone pipeline. IoU 0.5, score-ordered one-to-one matching,
car/bus/truck grouped: identical rules to the first evaluation round.
"""
import argparse
import json
import math
from pathlib import Path

from evaluate_vehicles import box_valid, score_frame
from refinement import VEHICLES


def phone_observation(record):
    if record.get('schemaVersion') != 2 or record.get('coordinateSpace') != 'camera_yuv_unrotated':
        raise ValueError('Unsupported phone observation schema')
    width, height = record.get('imageWidth'), record.get('imageHeight')
    if type(width) is not int or type(height) is not int or not (0 < width <= 8192 and 0 < height <= 8192):
        raise ValueError('Invalid phone image size')
    boxes = record.get('vehicleBoxes')
    if not isinstance(boxes, list):
        raise ValueError('Missing phone boxes')
    result = []
    for box in boxes:
        if not isinstance(box, list) or len(box) != 5:
            raise ValueError('Invalid phone box')
        x1, y1, x2, y2, score = box
        normalized = [x1 / width, y1 / height, x2 / width, y2 / height]
        if not box_valid(normalized) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError('Invalid phone box')
        result.append({'classId': 2, 'box': normalized, 'score': float(score)})
    return result


def evaluate(dataset, observations):
    if dataset.get('evaluationTarget') != 'phone':
        raise ValueError('Dataset is not a phone evaluation set')
    rows = []
    for sample in dataset['samples']:
        if sample['status'] != 'confirmed':
            continue
        if not sample.get('exhaustive') or not sample.get('reviewer'):
            raise ValueError('Confirmed sample requires exhaustive annotation and reviewer')
        truth = sample['objects']
        if any(o.get('classId') not in VEHICLES or not box_valid(o.get('box')) for o in truth):
            raise ValueError('Invalid ground-truth object')
        record = observations.get(sample['sessionId'], {}).get(int(sample['phoneSensorTimestampNs']))
        if record is None:
            raise ValueError('Phone observation missing for ' + sample['id'])
        predicted = phone_observation(record)
        row = dict(sampleId=sample['id'], sessionId=sample['sessionId'],
                   scenario=sample.get('scenario'), truth=len(truth), predicted=len(predicted),
                   **score_frame(truth, predicted))
        rows.append(row)
    totals = {name: sum(r[name] for r in rows) for name in ('tp', 'fp', 'fn')}
    tp, fp, fn = (totals[k] for k in ('tp', 'fp', 'fn'))
    groups = {}
    for row in rows:
        key = f"{row['scenario'] or 'unknown'}" if row['scenario'] else row['sessionId']
        group = groups.setdefault(key, {'samples': 0, 'tp': 0, 'fp': 0, 'fn': 0})
        group['samples'] += 1
        for name in ('tp', 'fp', 'fn'):
            group[name] += row[name]
    for group in groups.values():
        group['precision'] = group['tp'] / (group['tp'] + group['fp']) if group['tp'] + group['fp'] else None
        group['recall'] = group['tp'] / (group['tp'] + group['fn']) if group['tp'] + group['fn'] else None
    return {
        'status': 'evaluated' if rows else 'awaiting_annotations',
        'target': 'phone_saved_boxes',
        'confirmedFrames': len(rows),
        'skippedFrames': len(dataset['samples']) - len(rows),
        'iouThreshold': .5,
        'classPolicy': 'car/bus/truck grouped; no tracking or subtype accuracy',
        **totals,
        'precision': tp / (tp + fp) if tp + fp else None,
        'recall': tp / (tp + fn) if tp + fn else None,
        'groups': groups,
        'rows': rows,
    }


def load_observations(root):
    observations = {}
    for folder in sorted(Path(root).iterdir()):
        log = folder / 'perception.jsonl'
        if not folder.is_dir() or not log.is_file():
            continue
        records = {}
        for line in log.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if isinstance(row, dict) and 'vehicleBoxes' in row:
                records[int(row['sensorTimestampNs'])] = row
        observations[folder.name] = records
    return observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True, help='Folder that contains the session directories')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = evaluate(json.loads(args.dataset.read_text(encoding='utf-8')), load_observations(args.root))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
