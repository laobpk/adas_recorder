"""Offline spatial continuity diagnostics, not tracking or accuracy evaluation."""
import argparse
import json
import math
from pathlib import Path

from evaluate_vehicles import box_valid
from refinement import VEHICLES, iou


def match(left, right, threshold=.3):
    pairs = sorted(((iou(a['box'], b['box']), i, j)
                    for i, a in enumerate(left) for j, b in enumerate(right)), reverse=True)
    used_left, used_right, result = set(), set(), []
    for overlap, i, j in pairs:
        if overlap >= threshold and i not in used_left and j not in used_right:
            used_left.add(i)
            used_right.add(j)
            result.append((i, j))
    return result


def audit(run, max_gap=.3):
    if run.get('status') != 'complete':
        raise ValueError('Complete run required')
    frames = run['frames']
    times = [f['time'] for f in frames]
    if any(not math.isfinite(t) for t in times) or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError('Strictly increasing finite timestamps required')
    objects = [[o for o in f['objects'] if o['classId'] in VEHICLES] for f in frames]
    if any(not box_valid(o['box']) for row in objects for o in row):
        raise ValueError('Invalid vehicle box')
    events, eligible = [], 0
    for index in range(1, len(frames)-1):
        if max(times[index]-times[index-1], times[index+1]-times[index]) > max_gap:
            continue
        eligible += 1
        previous, current, following = objects[index-1:index+2]
        before, after = match(previous, current), match(current, following)
        supported = {j for _, j in before} | {i for i, _ in after}
        for j, obj in enumerate(current):
            if j not in supported:
                events.append({'kind': 'isolated_box', 'time': times[index], 'box': obj['box']})
        missing_left = [o for i, o in enumerate(previous) if i not in {a for a, _ in before}]
        missing_right = [o for j, o in enumerate(following) if j not in {b for _, b in after}]
        for a, b in match(missing_left, missing_right):
            events.append({'kind': 'possible_one_sample_gap', 'time': times[index],
                           'beforeBox': missing_left[a]['box'], 'afterBox': missing_right[b]['box']})
    return {'runId': run.get('id'), 'sessionId': run.get('sessionId'),
            'policy': {'iou': .3, 'maxAdjacentGapSeconds': max_gap, 'offlineFutureFrameUsed': True},
            'scope': 'Spatial overlap only; no identity, accuracy or missed-object ground truth',
            'frames': len(frames), 'eligibleInteriorFrames': eligible,
            'vehiclePredictions': sum(map(len, objects)),
            'isolatedBoxes': sum(e['kind'] == 'isolated_box' for e in events),
            'possibleOneSampleGaps': sum(e['kind'] == 'possible_one_sample_gap' for e in events),
            'events': events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', nargs='+', type=Path)
    args = parser.parse_args()
    results = [audit(json.loads(p.read_text(encoding='utf-8'))) for p in args.runs]
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(results, stream, ensure_ascii=False, indent=2)
    print(json.dumps([{k: v for k, v in r.items() if k != 'events'} for r in results]))


if __name__ == '__main__':
    main()
