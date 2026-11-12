"""Audit supplemental vehicle detections on a frozen development annotation set."""
import argparse
import copy
import hashlib
import json
import uuid
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path

from evaluate_vehicles import evaluate
from refinement import VEHICLES, iou
from perception import write_json


def filter_supplemental(run, threshold):
    if not 0 <= threshold <= 1:
        raise ValueError('Threshold outside [0, 1]')
    if run.get('experiment', {}).get('kind') != 'full_plus_crop':
        raise ValueError('Expected full-plus-crop experiment')
    result = copy.deepcopy(run)
    result.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(), elapsedSeconds=None)
    result['experiment'].update(supplementalScoreThreshold=threshold, derivedFromFusionRunId=run['id'])
    removed = 0
    for frame in result['frames']:
        rejected = [dict(o, exclusionReason='low_confidence') for o in frame['objects']
                    if o.get('detectionSource') == 'crop' and o['score'] < threshold]
        removed += len(rejected)
        frame.setdefault('excludedCropObjects', []).extend(rejected)
        frame['objects'] = [o for o in frame['objects']
                            if o.get('detectionSource') != 'crop' or o['score'] >= threshold]
        frame['supplementalObjects'] = [o for o in frame['objects'] if o.get('detectionSource') == 'crop']
    result['objectCount'] = sum(len(f['objects']) for f in result['frames'])
    result.setdefault('fusionCounts', {}).update(
        added=sum(len(f['supplementalObjects']) for f in result['frames']),
        low_confidence=run.get('fusionCounts', {}).get('low_confidence', 0) + removed)
    return result


def classify(truth, predicted):
    unmatched = set(range(len(truth)))
    rows = []
    for obj in sorted(predicted, key=lambda o: o['score'], reverse=True):
        overlaps = [iou(obj['box'], t['box']) for t in truth]
        best = max(unmatched, key=lambda i: overlaps[i], default=None)
        if best is not None and overlaps[best] >= .5:
            unmatched.remove(best)
            kind = 'matched'
        elif max(overlaps, default=0) >= .5:
            kind = 'duplicate'
        elif max(overlaps, default=0) >= .1:
            kind = 'localization_or_nearby'
        else:
            kind = 'unmatched_low_overlap'
        rows.append(dict(obj, category=kind, maxTruthIou=max(overlaps, default=0)))
    return rows


def main():
    from PIL import Image, ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--candidate-threshold', type=float, default=.45)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    project = args.workspace/'adas-recorder'
    dataset_path = project/'reports/20261018_vehicle_eval/annotations.json'
    dataset = json.loads(dataset_path.read_text(encoding='utf-8'))
    write_json(args.output/'annotation-snapshot.json', dataset)
    runs = {}
    for name in ('day', 'night'):
        run = json.loads((project/f'reports/20261018_crop/{name}-fusion.json').read_text(encoding='utf-8'))
        runs[run['sessionId']] = run
    baseline = {}
    for sid, run in runs.items():
        baseline[sid] = json.loads((args.workspace/'.adas-analysis/perception'/sid/(run['parentRunId']+'.json')).read_text(encoding='utf-8'))
    scores = {'annotationSha256': hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
              'baseline': evaluate(dataset, baseline), 'fusion': evaluate(dataset, runs), 'thresholds': []}
    for threshold in (.35, .45, .55, .65, .75, .85):
        filtered = {sid: filter_supplemental(run, threshold) for sid, run in runs.items()}
        score = evaluate(dataset, filtered)
        groups = {}
        for name in ('day', 'night'):
            subset = dict(dataset, samples=[s for s in dataset['samples'] if s['id'].startswith(name)])
            groups[name] = evaluate(subset, filtered)
        scores['thresholds'].append(dict(threshold=threshold, **score, groups=groups))
    write_json(args.output/'scores.json', scores)
    candidates = {sid: filter_supplemental(run, args.candidate_threshold) for sid, run in runs.items()}
    for sid, run in candidates.items():
        write_json(args.output/(sid+'-candidate.json'), run)
    write_json(args.output/'candidate-scores.json', evaluate(dataset, candidates))
    details = []
    for sample in dataset['samples']:
        if sample['status'] != 'confirmed':
            continue
        run = runs[sample['sessionId']]
        frame = next(f for f in run['frames'] if abs(f['time']-sample['time']) < 1e-6)
        objects = classify(sample['objects'], [o for o in frame['objects'] if o['classId'] in VEHICLES])
        details.append(dict(sampleId=sample['id'], time=sample['time'], objects=objects))
        path = project/'reports/20261018_vehicle_eval'/sample['image']
        if hashlib.sha256(path.read_bytes()).hexdigest() != sample['imageSha256']:
            raise ValueError('Image hash changed')
        canvas = Image.open(path).convert('RGB')
        draw = ImageDraw.Draw(canvas)
        width, height = canvas.size
        for obj in sample['objects']:
            draw.rectangle(tuple(v * (width if i % 2 == 0 else height) for i, v in enumerate(obj['box'])), outline='#32ee86', width=2)
        for index, obj in enumerate(objects):
            if obj['category'] == 'matched':
                continue
            box = tuple(v * (width if i % 2 == 0 else height) for i, v in enumerate(obj['box']))
            draw.rectangle(box, outline='#ff5265', width=2)
            draw.text((box[0], max(25, box[1]-14)), f"{index}: {obj['score']:.2f}", fill='white', stroke_width=1, stroke_fill='black')
        draw.rectangle((0, 0, width, 24), fill='black')
        draw.text((8, 5), f"{sample['id']} | green=human boxes | red=unmatched prediction (not necessarily nonexistent vehicle)", fill='white')
        canvas.save(args.output/(sample['id']+'.jpg'), quality=94)
    write_json(args.output/'errors.json', details)
    count = Counter(o['category'] for row in details for o in row['objects'] if o.get('detectionSource') == 'crop')
    print(json.dumps({'supplementalCategories': dict(count), 'scores': [
        {key: r[key] for key in ('threshold', 'tp', 'fp', 'fn', 'precision', 'recall')}
        for r in scores['thresholds']]}, indent=2))


if __name__ == '__main__':
    main()
