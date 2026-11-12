"""Size-stratified phone metrics: does precision depend on box height?"""
import argparse
import json
from pathlib import Path

from review_phone_errors import match

BANDS = [(0, 16), (16, 24), (24, 40), (40, 10_000)]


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
        # heights are reported in 1280x720 video pixels for comparability with annotation rules
        for truth_index, obj, value in pairs:
            rows.append(('tp', (obj['box'][3] - obj['box'][1]) * 720, sample['scenario']))
        for obj, best_iou, _ in false_positives:
            rows.append(('fp', (obj['box'][3] - obj['box'][1]) * 720, sample['scenario']))
        for obj in false_negatives:
            rows.append(('fn', (obj['box'][3] - obj['box'][1]) * 720, sample['scenario']))

    result = {}
    for low, high in BANDS:
        band = [row for row in rows if low <= row[1] < high]
        tp = sum(1 for row in band if row[0] == 'tp')
        fp = sum(1 for row in band if row[0] == 'fp')
        fn = sum(1 for row in band if row[0] == 'fn')
        result[f'{low}-{high if high < 10000 else "inf"}px'] = {
            'tp': tp, 'fp': fp, 'fn': fn,
            'precision': round(tp / (tp + fp), 3) if tp + fp else None,
            'recall': round(tp / (tp + fn), 3) if tp + fn else None,
        }
    totals = []
    for threshold in (0, 16, 24, 40):
        band = [row for row in rows if row[1] >= threshold]
        tp = sum(1 for row in band if row[0] == 'tp')
        fp = sum(1 for row in band if row[0] == 'fp')
        fn = sum(1 for row in band if row[0] == 'fn')
        totals.append({'minHeightPx': threshold, 'tp': tp, 'fp': fp, 'fn': fn,
                       'precision': round(tp / (tp + fp), 3) if tp + fp else None,
                       'recall': round(tp / (tp + fn), 3) if tp + fn else None})
    print(json.dumps({'bands': result, 'cumulative': totals}, indent=1))
    (args.dataset.parent / 'size-strata.json').write_text(
        json.dumps({'bands': result, 'cumulative': totals}, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
