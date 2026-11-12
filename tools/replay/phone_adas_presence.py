"""Presence-level ADAS metrics: did the phone see the nearby vehicle at all?

Strict IoU 0.5 penalises extent conventions (truck cab vs cab+trailer) and duplicate
boxes on the same vehicle, which matters for a detector benchmark but not for
"is there a vehicle near me". This script reports presence matching, duplicates and
pure phantoms separately, for the ADAS-relevant (near) subset.
"""
import argparse
import json
from pathlib import Path

from refinement import iou

NEAR_HEIGHT = 40  # 720p pixels, roughly 25-30 m with this camera


def center_bottom(box):
    return (box[0] + box[2]) / 2, box[3]


def inside(point, box, tol=0.01):
    return box[0] - tol <= point[0] <= box[2] + tol and box[1] - tol <= point[1] <= box[3] + tol


def presence_match(truth, predicted):
    """Greedy score-ordered presence matching; returns hits, duplicates, phantoms, misses."""
    used = set()
    pairs, duplicates, phantoms = [], [], []
    for obj in sorted(predicted, key=lambda o: o['score'], reverse=True):
        best, best_iou, best_key = None, 0.0, -1
        point = center_bottom(obj['box'])
        for index, target in enumerate(truth):
            if index in used:
                continue
            overlap = iou(obj['box'], target['box'])
            touch = inside(point, target['box']) or inside(center_bottom(target['box']), obj['box'])
            key = 2 if (overlap >= 0.25) else (1 if touch else 0)
            if key and (key, overlap) > (best_key, best_iou):
                best, best_iou, best_key = index, overlap, key
        if best is not None:
            used.add(best)
            pairs.append((best, obj, best_iou))
        else:
            overlap = max((iou(obj['box'], target['box']) for target in truth), default=0)
            if overlap >= 0.10:
                duplicates.append((obj, overlap))
            else:
                phantoms.append((obj, overlap))
    misses = [truth[i] for i in range(len(truth)) if i not in used]
    return pairs, duplicates, phantoms, misses


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.dataset.read_text(encoding='utf-8'))

    tally = {key: {'truth': 0, 'hit': 0, 'miss': 0, 'predicted': 0, 'duplicate': 0, 'phantom': 0}
             for key in ('all', 'near')}
    offsets = []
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
        pairs, duplicates, phantoms, misses = presence_match(sample['objects'], predicted)
        near_truth = [t for t in sample['objects'] if (t['box'][3] - t['box'][1]) * 720 >= NEAR_HEIGHT]
        near_hit = sum(1 for index, _, _ in pairs
                       if (sample['objects'][index]['box'][3] - sample['objects'][index]['box'][1]) * 720 >= NEAR_HEIGHT)
        near_miss = [t for t in near_truth if not any(sample['objects'][index] is t for index, _, _ in pairs)]
        near_pred = [p for p in predicted if (p['box'][3] - p['box'][1]) * 720 >= NEAR_HEIGHT]
        near_dup = [d for d, o in duplicates if (d['box'][3] - d['box'][1]) * 720 >= NEAR_HEIGHT]
        near_phantom = [p for p, o in phantoms if (p['box'][3] - p['box'][1]) * 720 >= NEAR_HEIGHT]
        for index, obj, value in pairs:
            target = sample['objects'][index]
            if (target['box'][3] - target['box'][1]) * 720 >= NEAR_HEIGHT:
                px, py = center_bottom(obj['box'])
                tx, ty = center_bottom(target['box'])
                offsets.append((abs(px - tx) * 1280, abs(py - ty) * 720))
        for key, truth, hit, miss, pred, dup, phantom in (
                ('all', len(sample['objects']), len(pairs), len(misses), len(predicted), len(duplicates), len(phantoms)),
                ('near', len(near_truth), near_hit, len(near_miss), len(near_pred), len(near_dup), len(near_phantom))):
            bucket = tally[key]
            bucket['truth'] += truth
            bucket['hit'] += hit
            bucket['miss'] += miss
            bucket['predicted'] += pred
            bucket['duplicate'] += dup
            bucket['phantom'] += phantom
        if near_miss or near_phantom:
            rows.append({'sample': sample['id'],
                         'nearMiss': [{'heightPx': round((t['box'][3] - t['box'][1]) * 720),
                                       'bottom': round(t['box'][3], 3)} for t in near_miss],
                         'nearPhantom': [{'score': round(p['score'], 2),
                                          'heightPx': round((p['box'][3] - p['box'][1]) * 720),
                                          'bottom': round(p['box'][3], 3)} for p in near_phantom]})

    for bucket in tally.values():
        bucket['recall'] = round(bucket['hit'] / bucket['truth'], 3) if bucket['truth'] else None
        bucket['phantomRate'] = round(bucket['phantom'] / bucket['predicted'], 3) if bucket['predicted'] else None
        bucket['duplicateRate'] = round(bucket['duplicate'] / bucket['predicted'], 3) if bucket['predicted'] else None
    result = {
        'nearHeightPx': NEAR_HEIGHT,
        'matchingRule': 'IoU>=0.25 or bottom-centre inside the other box; unmatched with IoU>=0.10 counts as duplicate, else phantom',
        'tally': tally,
        'localizationErrorPx': {
            'medianX': round(sorted(o[0] for o in offsets)[len(offsets) // 2], 1) if offsets else None,
            'medianY': round(sorted(o[1] for o in offsets)[len(offsets) // 2], 1) if offsets else None,
            'pairs': len(offsets),
        },
        'problemFrames': rows,
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))
    (args.dataset.parent / 'adas-presence.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
