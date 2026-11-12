"""Frozen-policy BGR support comparisons on labeled and unlabeled sequences."""
import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from audit_detection_stability import audit
from evaluate_vehicles import evaluate
from experiment_temporal_support import supported_candidate
from perception import write_json


def validate_dense(run):
    times = [f['time'] for f in run['frames']]
    fps = run['params']['fps']
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError('Invalid sampling rate')
    expected = 1/fps
    if len(times) < 3 or any(not math.isfinite(t) for t in times) or any(b <= a or b-a > expected*1.5 for a, b in zip(times, times[1:])):
        raise ValueError('Dense chronological sampled sequence required, not annotation-only frames')


def diagnose(run):
    result = audit(run)
    frames = {f['time']: f for f in run['frames']}
    sources, sizes, scores = Counter(), Counter(), Counter()
    for event in result['events']:
        if event['kind'] != 'isolated_box':
            continue
        obj = next(o for o in frames[event['time']]['objects'] if o['box'] == event['box'])
        sources[obj.get('detectionSource', 'full')] += 1
        width = (obj['box'][2]-obj['box'][0])*run['imageSize'][0]
        sizes['under32px' if width < 32 else '32to64px' if width < 64 else 'over64px'] += 1
        scores['under0.65' if obj['score'] < .65 else 'atLeast0.65'] += 1
    result.update(isolatedSources=dict(sources), isolatedWidths=dict(sizes), isolatedScores=dict(scores))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reports = args.root/'adas-recorder/reports'
    dataset_path = reports/'20261020_channel_order/annotation-snapshot.json'
    dataset = json.loads(dataset_path.read_text(encoding='utf-8'))
    paths = {
        'old_day': reports/'20261021_old_day_bgr_sequence/fusion.json',
        'old_night': reports/'20261020_bgr_night_sequence/fusion.json',
        'new_day': reports/'20261021_day_bgr/fusion.json',
        'new_night': reports/'20261021_new_night_bgr/fusion.json',
    }
    source = {name: json.loads(path.read_text(encoding='utf-8')) for name, path in paths.items()}
    for run in source.values():
        validate_dense(run)
    # Predeclared policies reuse previous experiments; no optimization against new frames.
    policies = {'unchanged': None, 'past65weak': (.65, .35),
                'past65': (.65, .45), 'past75': (.75, .45)}
    report = {'annotationSha256': hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
              'inputSha256': {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()},
              'scope': 'Development regression plus unlabeled spatial diagnostics; not independent accuracy',
              'methods': {}}
    for name, policy in policies.items():
        runs = {key: (value if policy is None else supported_candidate(value, strong=policy[0], previous_score=policy[1]))
                for key, value in source.items()}
        labeled = {runs[key]['sessionId']: runs[key] for key in ('old_day', 'old_night')}
        groups = {group: evaluate(dict(dataset, samples=[s for s in dataset['samples'] if s['id'].startswith(group)]), labeled)
                  for group in ('day', 'night')}
        diagnostics = {key: diagnose(run) for key, run in runs.items()}
        report['methods'][name] = {'score': evaluate(dataset, labeled), 'groups': groups, 'diagnostics': diagnostics}
        for key, run in runs.items():
            write_json(args.output/f'{name}-{key}.json', run)
        print(json.dumps({'policy': name, 'score': {k: report['methods'][name]['score'][k] for k in ('tp', 'fp', 'fn')},
                          'groups': {g: {k: s[k] for k in ('tp', 'fp', 'fn')} for g, s in groups.items()},
                          'diagnostics': {key: {k: d[k] for k in ('isolatedBoxes', 'possibleOneSampleGaps', 'isolatedSources', 'isolatedWidths', 'isolatedScores')}
                                          for key, d in diagnostics.items()}}, ensure_ascii=False), flush=True)
    write_json(args.output/'report.json', report)
    write_json(args.output/'annotation-snapshot.json', dataset)


if __name__ == '__main__':
    main()
