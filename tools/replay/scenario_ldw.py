"""Scenario breakdown for the shadow LDW: straight, curve, construction, no-line.

Curvature is approximated by how fast the fitted lane slope changes over ~3 s; the
construction windows come from the recorded review notes. Statistics only - no
tuning, no change to the default behaviour.
"""
import json
from collections import Counter, defaultdict

import hug_boundary as hb
import shadow_ldw as sl

OUT = hb.ROOT / 'reports/20261108_scenarios'
CONSTRUCTION = [(997.0, 1099.0), (1740.0, 1744.0)]
CURVE_SLOPE_RATE = 0.15   # normalized x per normalized y per second
STRAIGHT_SLOPE_RATE = 0.05


def in_construction(time):
    return any(start <= time <= end for start, end in CONSTRUCTION)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = hb.load_rows()
    state = {frame['time']: frame for frame in
             (json.loads(line) for line in (hb.ROOT / 'reports/20261108_ldw_state/frames.jsonl').read_text(encoding='utf-8').splitlines())}
    events = json.loads((hb.ROOT / 'reports/20261108_ldw_state/events.json').read_text(encoding='utf-8'))['events']

    slopes = []
    for time, rows in records:
        right_fit, _ = sl.fit_side(rows, sl.SIDES['right'], 'right')
        left_fit, _ = sl.fit_side(rows, sl.SIDES['left'], 'left')
        slopes.append((time, left_fit['slope'] if left_fit else None, right_fit['slope'] if right_fit else None))

    def rate(index):
        time, _, right = slopes[index]
        for back in range(index - 1, max(-1, index - 6), -1):
            previous_time, _, previous_right = slopes[back]
            if previous_right is None or right is None:
                continue
            dt = time - previous_time
            if dt > 0:
                return abs(right - previous_right) / dt
        return None

    frames = []
    for index, (time, left_slope, right_slope) in enumerate(slopes):
        if in_construction(time):
            scene = 'construction'
        elif left_slope is None and right_slope is None:
            scene = 'no_line'
        else:
            value = rate(index)
            if value is None:
                scene = 'unknown_geometry'
            elif value >= CURVE_SLOPE_RATE:
                scene = 'curve'
            elif value <= STRAIGHT_SLOPE_RATE:
                scene = 'straight'
            else:
                scene = 'transition'
        frame = state.get(round(time, 3), {})
        frames.append({'time': round(time, 3), 'scene': scene, 'status': frame.get('status', 'unknown')})

    stats = defaultdict(lambda: {'frames': 0, 'status': Counter(), 'events': 0})
    for frame in frames:
        stats[frame['scene']]['frames'] += 1
        stats[frame['scene']]['status'][frame['status']] += 1
    for event in events:
        scene = min(frames, key=lambda frame: abs(frame['time'] - event['start']))['scene']
        stats[scene]['events'] += 1

    summary = {'scope': 'scenario breakdown of LDW states and events; includes construction windows from review notes',
               'curveSlopeRate': CURVE_SLOPE_RATE, 'straightSlopeRate': STRAIGHT_SLOPE_RATE,
               'scenes': {scene: {'frames': value['frames'], 'events': value['events'],
                                  'status': dict(value['status'])} for scene, value in sorted(stats.items())},
               'totalFrames': len(frames), 'totalEvents': len(events)}
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary['scenes'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
