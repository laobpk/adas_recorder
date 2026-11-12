"""Combine already edge-filtered crop detections across input scales."""
import argparse
import copy
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from audit_fusion_errors import filter_supplemental
from evaluate_vehicles import evaluate
from perception import write_json
from refinement import VEHICLES, iou


def combine(primary, secondary):
    for key in ('sourceSignature', 'imageSize', 'modelSha256', 'sessionId'):
        if primary[key] != secondary[key]:
            raise ValueError(f'Mismatched {key}')
    result = copy.deepcopy(primary)
    result.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(), elapsedSeconds=None)
    result['experiment'] = dict(result.get('experiment', {}), kind='multiscale_union',
        primaryRunId=primary['id'], secondaryRunId=secondary['id'], duplicateIou=.45,
        scope='annotated_frames_only')
    added = 0
    for frame in result['frames']:
        candidates = [f for f in secondary['frames'] if abs(f['time']-frame['time']) < 1e-6]
        if len(candidates) != 1:
            raise ValueError('Exact secondary frame missing or duplicated')
        for obj in sorted(candidates[0]['objects'], key=lambda o: o['score'], reverse=True):
            if obj.get('detectionSource') != 'crop' or obj['classId'] not in VEHICLES:
                continue
            if any(p['classId'] in VEHICLES and iou(obj['box'], p['box']) >= .45 for p in frame['objects']):
                continue
            frame['objects'].append(dict(copy.deepcopy(obj), supplementalRunId=secondary['id']))
            added += 1
        frame['supplementalObjects'] = [o for o in frame['objects'] if o.get('detectionSource') == 'crop']
    result['objectCount'] = sum(len(f['objects']) for f in result['frames'])
    result['unionAddedCount'] = added
    result.pop('fusionCounts', None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    dataset = json.loads((args.input/'annotation-snapshot.json').read_text(encoding='utf-8'))
    write_json(args.output/'annotation-snapshot.json', dataset)
    methods = {'old_plus512': {}, 'old_plus384': {}, '512_plus384': {}}
    for scene in ('day', 'night'):
        old = filter_supplemental(json.loads((args.project/f'reports/20261018_crop/{scene}-fusion.json').read_text(encoding='utf-8')), .45)
        sid = old['sessionId']
        old['frames'] = [f for f in old['frames'] if any(s['sessionId']==sid and s['status']=='confirmed' and abs(s['time']-f['time'])<1e-6 for s in dataset['samples'])]
        old['processedFrames'] = len(old['frames'])
        scales = {size: json.loads((args.input/f'{scene}-center{size}-fusion.json').read_text(encoding='utf-8')) for size in (512,384)}
        for name, a,b in [('old_plus512',old,scales[512]), ('old_plus384',old,scales[384]), ('512_plus384',scales[512],scales[384])]:
            result = combine(a,b)
            methods[name][sid] = result
            write_json(args.output/f'{scene}-{name}.json', result)
    scores = {}
    for name,runs in methods.items():
        scores[name] = evaluate(dataset,runs)
        scores[name]['groups'] = {group: evaluate(dict(dataset,samples=[s for s in dataset['samples'] if s['id'].startswith(group)]),runs) for group in ('day','night')}
    write_json(args.output/'scores.json',scores)
    print(json.dumps({name:{k:s[k] for k in ('tp','fp','fn','precision','recall')} for name,s in scores.items()},indent=2))


if __name__ == '__main__':
    main()
