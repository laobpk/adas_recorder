"""Offline causal support experiment on existing supplemental detections."""
import argparse
import copy
import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path

from audit_fusion_errors import filter_supplemental, classify
from evaluate_vehicles import evaluate
from perception import write_json
from refinement import VEHICLES, iou


def supported_candidate(run, strong=.65, overlap=.3, window=.45, previous_score=.45):
    if run.get('experiment', {}).get('kind') != 'full_plus_crop' or run.get('status') != 'complete':
        raise ValueError('Complete fusion required')
    if not all(math.isfinite(v) for v in (strong, overlap, window, previous_score)) or not (0 <= strong <= 1 and 0 < overlap <= 1 and window > 0 and 0 <= previous_score <= 1):
        raise ValueError('Invalid support policy')
    times = [f['time'] for f in run['frames']]
    if any(not math.isfinite(t) for t in times) or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError('Frames must be strictly chronological')
    output = copy.deepcopy(run)
    output.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(), elapsedSeconds=None)
    output['experiment'].update(derivedFromFusionRunId=run['id'], temporalSupport={
        'version': 'past-support-v1', 'strongScore': strong, 'minimumIou': overlap,
        'windowSeconds': window, 'minimumPreviousScore': previous_score,
        'meaning': 'Spatial overlap evidence, not track identity; no missing boxes synthesized'})
    rejected = 0
    for index, frame in enumerate(output['frames']):
        kept = []
        for obj in frame['objects']:
            if obj.get('detectionSource') != 'crop':
                kept.append(obj)
                continue
            evidence = []
            for previous in reversed(run['frames'][:index]):
                if frame['time'] - previous['time'] > window:
                    break
                matches = [p for p in previous['objects'] if p['classId'] in VEHICLES
                           and p['score'] >= previous_score and iou(obj['box'], p['box']) >= overlap]
                if matches:
                    evidence.append({'time': previous['time'], 'maxIou': max(iou(obj['box'], p['box']) for p in matches)})
            obj['pastSupport'] = evidence
            if obj['score'] >= strong or evidence:
                kept.append(obj)
            else:
                frame.setdefault('excludedCropObjects', []).append(dict(obj, exclusionReason='no_past_support'))
                rejected += 1
        frame['objects'] = kept
        frame['supplementalObjects'] = [o for o in kept if o.get('detectionSource') == 'crop']
    output['objectCount'] = sum(len(f['objects']) for f in output['frames'])
    output.setdefault('fusionCounts', {}).update(added=sum(len(f['supplementalObjects']) for f in output['frames']),
                                                no_past_support=rejected)
    return output


def main():
    from PIL import Image, ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    project = args.workspace/'adas-recorder'
    annotation = project/'reports/20261018_vehicle_eval/annotations.json'
    dataset = json.loads(annotation.read_text(encoding='utf-8'))
    write_json(args.output/'annotation-snapshot.json', dataset)
    raw = {}
    for name in ('day', 'night'):
        run = json.loads((project/f'reports/20261018_crop/{name}-fusion.json').read_text(encoding='utf-8'))
        raw[run['sessionId']] = run
    methods = {'score045': {sid: filter_supplemental(run, .45) for sid, run in raw.items()}}
    for strong in (.55, .65, .75):
        methods[f'past{int(strong*100)}'] = {sid: supported_candidate(run, strong=strong) for sid, run in raw.items()}
    methods['past65weak'] = {sid: supported_candidate(run, previous_score=.35) for sid, run in raw.items()}
    scores = {'annotationSha256': hashlib.sha256(annotation.read_bytes()).hexdigest(), 'methods': {}}
    for name, runs in methods.items():
        score = evaluate(dataset, runs)
        score['groups'] = {group: evaluate(dict(dataset, samples=[s for s in dataset['samples'] if s['id'].startswith(group)]), runs)
                           for group in ('day', 'night')}
        scores['methods'][name] = score
        for sid, run in runs.items():
            write_json(args.output/f'{name}-{sid}.json', run)
    write_json(args.output/'scores.json', scores)
    diagnostics = []
    for sample in dataset['samples']:
        if sample['status'] != 'confirmed':
            continue
        image_path = project/'reports/20261018_vehicle_eval'/sample['image']
        if hashlib.sha256(image_path.read_bytes()).hexdigest() != sample['imageSha256']:
            raise ValueError('Image changed')
        image = Image.open(image_path).convert('RGB')
        width, height = image.size
        sheet = Image.new('RGB', (width*2, height+30), '#151515')
        sample_rows = {}
        for column, name in enumerate(('score045', 'past65weak')):
            frame = next(f for f in methods[name][sample['sessionId']]['frames'] if abs(f['time']-sample['time']) < 1e-6)
            classified = classify(sample['objects'], [o for o in frame['objects'] if o['classId'] in VEHICLES])
            sample_rows[name] = classified
            panel = image.copy()
            draw = ImageDraw.Draw(panel)
            for truth in sample['objects']:
                draw.rectangle(tuple(v*(width if i%2==0 else height) for i,v in enumerate(truth['box'])), outline='#41e184', width=2)
            for obj in classified:
                box = tuple(v*(width if i%2==0 else height) for i,v in enumerate(obj['box']))
                draw.rectangle(box, outline='#44bfff' if obj['category']=='matched' else '#ff4a69', width=2)
            sheet.paste(panel, (column*width, 30))
            ImageDraw.Draw(sheet).text((column*width+10, 8), f'{sample["id"]} | {name} | green: human, blue: matched, red: unmatched', fill='white')
        sheet.save(args.output/(sample['id']+'-compare.jpg'), quality=93)
        diagnostics.append({'sampleId': sample['id'], 'methods': sample_rows})
    write_json(args.output/'diagnostics.json', diagnostics)
    print(json.dumps({name: {k: score[k] for k in ('tp','fp','fn','precision','recall')}
                      for name, score in scores['methods'].items()}, indent=2))


if __name__ == '__main__':
    main()
