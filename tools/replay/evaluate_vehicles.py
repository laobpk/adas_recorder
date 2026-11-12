"""Frame-level vehicle evaluation on explicitly confirmed exhaustive annotations."""
import argparse
import json
import math
from pathlib import Path

from refinement import VEHICLES, iou


def box_valid(box):
    return (isinstance(box, list) and len(box) == 4 and
            all(type(v) in (int, float) and math.isfinite(v) for v in box) and
            0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1)


def score_frame(truth, predicted, threshold=.5):
    # Score-ordered, one-to-one matching; duplicate predictions count as false positives.
    unmatched = set(range(len(truth)))
    tp = 0
    for obj in sorted(predicted, key=lambda o: o['score'], reverse=True):
        best = max(unmatched, key=lambda i: iou(obj['box'], truth[i]['box']), default=None)
        if best is not None and iou(obj['box'], truth[best]['box']) >= threshold:
            unmatched.remove(best)
            tp += 1
    return {'tp': tp, 'fp': len(predicted)-tp, 'fn': len(unmatched)}


def evaluate(dataset, runs):
    if dataset.get('scope') != 'all_visible_motor_vehicles' or dataset.get('schemaVersion') != 1:
        raise ValueError('Unsupported annotation scope/schema')
    rows = []
    skipped = 0
    seen = set()
    for sample in dataset['samples']:
        key = (sample['sessionId'], sample['time'])
        if key in seen:
            raise ValueError('Duplicate sample')
        seen.add(key)
        if sample['status'] != 'confirmed':
            skipped += 1
            continue
        if not sample.get('exhaustive') or not sample.get('reviewer'):
            raise ValueError('Confirmed sample requires exhaustive annotation and reviewer')
        truth = sample['objects']
        if any(o.get('classId') not in VEHICLES or not box_valid(o.get('box')) for o in truth):
            raise ValueError('Invalid ground-truth object')
        run = runs[sample['sessionId']]
        if run['sourceSignature'] != sample['sourceSignature'] or run['imageSize'] != sample['imageSize']:
            raise ValueError('Source/image size mismatch')
        frames = [f for f in run['frames'] if abs(f['time']-sample['time']) < 1e-6]
        if len(frames) != 1:
            raise ValueError('Exact frame prediction missing or duplicated')
        predicted = [o for o in frames[0]['objects'] if o['classId'] in VEHICLES]
        if any(not box_valid(o.get('box')) or not math.isfinite(o['score']) for o in predicted):
            raise ValueError('Invalid prediction')
        rows.append(dict(sampleId=sample['id'], **score_frame(truth, predicted)))
    totals = {name: sum(r[name] for r in rows) for name in ('tp', 'fp', 'fn')}
    tp, fp, fn = (totals[k] for k in ('tp', 'fp', 'fn'))
    return {'status': 'evaluated' if rows else 'awaiting_annotations',
            'confirmedFrames': len(rows), 'skippedFrames': skipped, 'iouThreshold': .5,
            'classPolicy': 'car/bus/truck grouped; not subtype accuracy or tracking',
            **totals, 'precision': tp/(tp+fp) if tp+fp else None,
            'recall': tp/(tp+fn) if tp+fn else None, 'rows': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    runs = [json.loads(p.read_text(encoding='utf-8')) for p in args.runs]
    if len({r['sessionId'] for r in runs}) != len(runs):
        raise ValueError('Provide one run per session')
    print(json.dumps(evaluate(json.loads(args.dataset.read_text(encoding='utf-8')),
                              {r['sessionId']: r for r in runs}), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
