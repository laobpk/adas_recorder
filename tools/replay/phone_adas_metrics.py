"""ADAS-oriented metrics: score only targets that can affect driving.

The project is an ADAS prototype, not a general detector benchmark, so the primary
numbers here are for nearby objects in the ego corridor. "All visible vehicles"
stays as the secondary number because the annotation scope keeps it.

Relevance is a geometric proxy, not measured distance: box height in 720p and the
box bottom edge (contact point) stand in for range until calibration exists.
"""
import argparse
import json
from pathlib import Path

from review_phone_errors import match

RULES = {
    'all': lambda box: True,
    'near40': lambda box: (box[3] - box[1]) * 720 >= 40,
    'near24': lambda box: (box[3] - box[1]) * 720 >= 24,
    'corridor': lambda box: abs((box[0] + box[2]) / 2 - 0.5) <= 0.35,
    'adas': lambda box: (box[3] - box[1]) * 720 >= 40 and abs((box[0] + box[2]) / 2 - 0.5) <= 0.35,
    'close_low': lambda box: box[3] >= 0.60 and (box[3] - box[1]) * 720 >= 24,
}


def metrics(rows, rule):
    tp = fp = fn = 0
    missed = []
    false_positives = []
    for row, box, kind in rows:
        if not rule(box):
            continue
        if kind == 'tp':
            tp += 1
        elif kind == 'fp':
            fp += 1
            false_positives.append(row)
        else:
            fn += 1
            missed.append(row)
    return {
        'tp': tp, 'fp': fp, 'fn': fn,
        'precision': round(tp / (tp + fp), 3) if tp + fp else None,
        'recall': round(tp / (tp + fn), 3) if tp + fn else None,
        'missed': missed,
        'falsePositives': false_positives,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    rows = []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        folder = args.root / sample['sessionId']
        record = None
        for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
            item = json.loads(line)
            if isinstance(item, dict) and int(item.get('sensorTimestampNs', 0)) == int(sample['phoneSensorTimestampNs']):
                record = item
                break
        if record is None:
            continue
        width, height = record['imageWidth'], record['imageHeight']
        predicted = [{'box': [b[0] / width, b[1] / height, b[2] / width, b[3] / height], 'score': b[4]}
                     for b in record['vehicleBoxes']]
        pairs, false_positives, false_negatives = match(sample['objects'], predicted)
        for index, obj, value in pairs:
            rows.append(({'sample': sample['id'], 'kind': 'tp', 'score': round(obj['score'], 2),
                          'heightPx': round((obj['box'][3] - obj['box'][1]) * 720),
                          'bottom': round(obj['box'][3], 3)}, obj['box'], 'tp'))
        for obj, best_iou, _ in false_positives:
            rows.append(({'sample': sample['id'], 'kind': 'fp', 'score': round(obj['score'], 2),
                          'heightPx': round((obj['box'][3] - obj['box'][1]) * 720),
                          'bottom': round(obj['box'][3], 3)}, obj['box'], 'fp'))
        for obj in false_negatives:
            rows.append(({'sample': sample['id'], 'kind': 'fn',
                          'heightPx': round((obj['box'][3] - obj['box'][1]) * 720),
                          'bottom': round(obj['box'][3], 3),
                          'centerX': round((obj['box'][0] + obj['box'][2]) / 2, 3)}, obj['box'], 'fn'))

    result = {name: metrics(rows, rule) for name, rule in RULES.items()}
    summary = {name: {k: v for k, v in value.items() if k not in ('missed', 'falsePositives')}
               for name, value in result.items()}
    payload = {'metrics': summary,
               'adasMisses': result['adas']['missed'],
               'near40Misses': result['near40']['missed'],
               'adasFalsePositives': result['adas']['falsePositives']}
    print(json.dumps(payload, ensure_ascii=False, indent=1))
    args.dataset.parent.joinpath('adas-metrics.json').write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
