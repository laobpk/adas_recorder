"""Blend mutually overlapping full/crop boxes; development experiment only."""
import argparse
import copy
import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path

from evaluate_vehicles import evaluate
from perception import write_json
from refinement import VEHICLES, iou


def consensus(run, weight=.5):
    if not math.isfinite(weight) or not 0 <= weight <= 1:
        raise ValueError('Invalid crop weight')
    if run.get('experiment', {}).get('kind') != 'full_plus_crop':
        raise ValueError('Fusion required')
    result = copy.deepcopy(run)
    result.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(), elapsedSeconds=None)
    result['experiment'].update(boxConsensus={'version': 'full-crop-consensus-v1', 'cropWeight': weight,
                                             'minimumIou': .45, 'sourceRunId': run['id']})
    changed = 0
    for frame in result['frames']:
        crops = [o for o in frame.get('excludedCropObjects', [])
                 if o.get('exclusionReason') == 'duplicate' and o['classId'] in VEHICLES]
        originals = [o for o in frame['objects'] if o['classId'] in VEHICLES and o.get('detectionSource') != 'crop']
        pairs = sorted(((iou(a['box'], b['box']), i, j) for i,a in enumerate(originals)
                        for j,b in enumerate(crops)), reverse=True)
        used_a, used_b = set(), set()
        for overlap, i, j in pairs:
            if overlap < .45:
                break
            if i in used_a or j in used_b:
                continue
            used_a.add(i)
            used_b.add(j)
            obj, crop = originals[i], crops[j]
            obj['boxConsensusEvidence'] = {'originalBox': list(obj['box']), 'cropBox': list(crop['box']), 'iou': overlap}
            obj['box'] = [(1-weight)*a + weight*b for a,b in zip(obj['box'], crop['box'])]
            changed += 1
    result['boxConsensusCount'] = changed
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    dataset = json.loads((args.input/'annotation-snapshot.json').read_text(encoding='utf-8'))
    write_json(args.output/'annotation-snapshot.json', dataset)
    runs = {}
    for path in args.input.glob('score045-*.json'):
        run = json.loads(path.read_text(encoding='utf-8'))
        runs[run['sessionId']] = run
    scores = {'score045': evaluate(dataset, runs)}
    for weight in (.25, .5, .75):
        name = f'consensus{int(weight*100)}'
        candidates = {sid: consensus(run, weight) for sid, run in runs.items()}
        scores[name] = evaluate(dataset, candidates)
        scores[name]['groups'] = {group: evaluate(dict(dataset, samples=[s for s in dataset['samples'] if s['id'].startswith(group)]), candidates)
                                 for group in ('day','night')}
        for sid, run in candidates.items():
            write_json(args.output/f'{name}-{sid}.json', run)
    write_json(args.output/'scores.json', scores)
    print(json.dumps({name: {k: score[k] for k in ('tp','fp','fn','precision','recall')}
                      for name, score in scores.items()}, indent=2))


if __name__ == '__main__':
    main()
