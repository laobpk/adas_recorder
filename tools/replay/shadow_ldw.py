"""Shadow lane-departure evaluator with explicit UNKNOWN states and uncertainty.

Boundary: fixed tire-edge corridor from the two hug frames (see calibration/hug-corridor.json).
Per frame and side the observed line is merged across dash fragments and compared with
the boundary. Each side gets a state:
  clear   - line is more than 30 px outside the tire edge
  near    - line is within 30 px outside (or just inside) the tire edge
  crossed - line is more than 50 px inside the tire edge
  unknown - no trustworthy line (reason recorded)
Offline observation only; no steering, braking or in-car warning.
"""
import bisect
import json
from pathlib import Path

import numpy as np

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261108_ldw_state'
CLOSE_PX = 20.0
CROSSED_PX = -50.0
CLEAR_PX = 30.0
MIN_FRAMES = 2
MERGE_GAP_S = 1.6
UNCERTAINTY_BASE_PX = 8.0
SPEED_GATE_MPS = 4.17  # 15 km/h: parking manoeuvres and garages are out of scope for LDW
SIDES = {'left': hb.line_from(hb.LEFT_POINTS), 'right': hb.line_from(hb.RIGHT_POINTS)}


def load_speeds(folder=None, *, with_fix_time=False):
    import csv
    folder = Path(folder) if folder is not None else hb.SESSION
    path = folder / 'gps.csv'
    if not path.is_file():
        return []
    with (folder / 'camera_timestamps.csv').open(encoding='utf-8-sig', newline='') as stream:
        origin = int(next(csv.DictReader(stream))['sensor_timestamp_ns'])
    speeds = []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            try:
                elapsed = int(row['elapsed_ns'])
                arrival = (elapsed - origin) / 1e9
                value = float(row['speed_mps'])
            except (KeyError, TypeError, ValueError):
                continue
            if with_fix_time:
                try:
                    fix = (int(row.get('location_elapsed_ns') or elapsed) - origin) / 1e9
                except (TypeError, ValueError):
                    fix = float('nan')
                speeds.append((arrival, value, fix))
            else:
                speeds.append((arrival, value))
    speeds.sort(key=lambda sample: sample[0])
    return speeds


def speed_at(speeds, time, max_age_s=3.0):
    """Use the last GPS sample that had already arrived, never a future one.

    Returns None when there is no sample or the last one is older than max_age_s,
    so the caller can mark the frame as gps_unavailable instead of silently skipping
    the low-speed gate.
    """
    if not speeds:
        return None
    index = bisect.bisect_right([item[0] for item in speeds], time) - 1
    if index < 0:
        return None
    sample_time, value = speeds[index]
    return value if time - sample_time <= max_age_s else None


def fit_side(rows, boundary, side, inner=0.02, outer=0.15, row_min=0.58, row_max=0.84):
    """Return (fit, reason). reason is 'ok' or the UNKNOWN cause."""
    if not any(row['runs'] for row in rows):
        return None, 'no_line'
    points = []
    for row in rows:
        if not row_min <= row['y'] <= row_max:
            continue
        edge = hb.at(boundary, row['y'])
        low, high = (edge - outer, edge + inner) if side == 'left' else (edge - inner, edge + outer)
        for x1, x2 in row['runs']:
            center = (x1 + x2) / 2
            if low <= center <= high:
                points.append((row['y'], center))
    if len(points) < 3:
        return None, 'line_not_near_boundary'
    rows_seen = {round(p[0], 3) for p in points}
    if len(rows_seen) < 3 or max(rows_seen) - min(rows_seen) < 0.05:
        return None, 'too_few_rows'
    ys = np.array([p[0] for p in points])
    xs = np.array([p[1] for p in points])
    slope, intercept = np.polyfit(ys, xs, 1)
    residual = float(np.abs(xs - (slope * ys + intercept)).max())
    if residual > 0.02:
        return None, 'mixed_lines'
    return {'slope': float(slope), 'intercept': float(intercept), 'residual': residual}, 'ok'


def side_state(rows, side, boundary, speed=None):
    if speed is None:
        return {'distancePx': None, 'uncertaintyPx': None, 'status': 'unknown', 'reason': 'gps_unavailable'}
    if speed < SPEED_GATE_MPS:
        return {'distancePx': None, 'uncertaintyPx': None, 'status': 'unknown', 'reason': 'low_speed'}
    fit, reason = fit_side(rows, boundary, side)
    if fit is None:
        return {'distancePx': None, 'uncertaintyPx': None, 'status': 'unknown', 'reason': reason}
    if side == 'left':
        values = [(hb.at(boundary, y) - hb.at(fit, y)) * 1280 for y in hb.ROWS]
    else:
        values = [(hb.at(fit, y) - hb.at(boundary, y)) * 1280 for y in hb.ROWS]
    distance = round(min(values), 1)
    uncertainty = round(fit['residual'] * 1280 + UNCERTAINTY_BASE_PX, 1)
    if distance <= CROSSED_PX:
        status = 'crossed'
    elif distance <= CLEAR_PX:
        status = 'near'
    else:
        status = 'clear'
    return {'distancePx': distance, 'uncertaintyPx': uncertainty, 'status': status, 'reason': 'ok'}


def frame_status(sides):
    statuses = [sides[side]['status'] for side in SIDES]
    if all(s == 'unknown' for s in statuses):
        return 'unknown'
    if 'crossed' in statuses:
        return 'crossed'
    if 'near' in statuses:
        return 'near'
    if all(s == 'clear' for s in statuses):
        return 'clear'
    return 'partial'


def build_events(frames):
    events = []
    for side in SIDES:
        run = []
        for frame in frames:
            value = frame['distance'][side]
            near = value is not None and np.isfinite(value) and value <= CLEAR_PX
            if run and (frame['time'] - run[-1]['time'] > MERGE_GAP_S or frame['time'] <= run[-1]['time']):
                if len(run) >= MIN_FRAMES:
                    events.append(make_event(side, run))
                run = []
            if near:
                run.append(frame)
            elif run:
                if len(run) >= MIN_FRAMES:
                    events.append(make_event(side, run))
                run = []
        if len(run) >= MIN_FRAMES:
            events.append(make_event(side, run))
    merged = []
    for event in sorted(events, key=lambda e: e['start']):
        if merged and merged[-1]['side'] == event['side'] and event['start'] - merged[-1]['end'] <= MERGE_GAP_S:
            merged[-1]['end'] = event['end']
            merged[-1]['frames'] += event['frames']
            merged[-1]['minDistancePx'] = min(merged[-1]['minDistancePx'], event['minDistancePx'])
            merged[-1]['crossedFrames'] += event['crossedFrames']
            merged[-1]['maxConsecutiveCrossed'] = max(merged[-1]['maxConsecutiveCrossed'], event['maxConsecutiveCrossed'])
            merged[-1]['containsCrossed'] = merged[-1]['crossedFrames'] > 0
            merged[-1]['severity'] = 'crossed' if merged[-1]['maxConsecutiveCrossed'] >= MIN_FRAMES else 'near'
        else:
            merged.append(event)
    return merged


def make_event(side, run):
    distance = min(r['distance'][side] for r in run)
    count = streak = longest = 0
    for frame in run:
        crossed = frame['distance'][side] <= CROSSED_PX
        count += crossed
        streak = streak + 1 if crossed else 0
        longest = max(longest, streak)
    return {'side': side, 'start': round(run[0]['time'], 3), 'end': round(run[-1]['time'], 3),
            'frames': len(run), 'minDistancePx': distance,
            'crossedFrames': count, 'containsCrossed': count > 0, 'maxConsecutiveCrossed': longest,
            'severity': 'crossed' if longest >= MIN_FRAMES else 'near'}


def load_lines(session=None):
    """Session-specific calibration if present, otherwise the default corridor.

    Callers that must not guess (the ADAS page) pass a session and treat the
    'default' source as uncalibrated instead of presenting it as measured.
    """
    session = Path(session) if session is not None else hb.SESSION
    path = hb.ROOT / 'calibration/sessions' / f'{session.name}.json'
    if path.is_file():
        data = json.loads(path.read_text(encoding='utf-8'))
        return {'left': data['left'], 'right': data['right']}, 'session'
    return SIDES, 'default'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = hb.load_rows()
    speeds = load_speeds()
    lines, calibration_source = load_lines()
    frames = []
    for time, rows in records:
        speed = speed_at(speeds, time)
        sides = {side: side_state(rows, side, lines[side], speed) for side in SIDES}
        frames.append({'time': round(time, 3),
                       'distance': {side: sides[side]['distancePx'] for side in SIDES},
                       'sides': sides, 'status': frame_status(sides)})
    events = build_events(frames)
    (OUT / 'frames.jsonl').write_text('\n'.join(json.dumps(f, ensure_ascii=False) for f in frames), encoding='utf-8')
    reason_counts, status_counts = {}, {}
    for frame in frames:
        status_counts[frame['status']] = status_counts.get(frame['status'], 0) + 1
        for side in SIDES:
            item = frame['sides'][side]
            key = f"{side}:{item['reason']}"
            reason_counts[key] = reason_counts.get(key, 0) + 1
    summary = {
        'eventSchemaVersion': 2,
        'scope': 'offline shadow LDW with UNKNOWN reasons and per-side uncertainty; image-space; no control',
        'closePx': CLOSE_PX, 'crossedPx': CROSSED_PX, 'clearPx': CLEAR_PX, 'minFrames': MIN_FRAMES,
        'frames': len(frames), 'statusCounts': status_counts, 'reasonCounts': reason_counts,
        'calibrationSource': calibration_source,
        'eventCount': len(events), 'eventsBySide': {side: sum(1 for e in events if e['side'] == side) for side in SIDES},
        'eventsBySeverity': {level: sum(1 for e in events if e['severity'] == level) for level in ('crossed', 'near')},
        'events': events,
    }
    (OUT / 'events.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: summary[key] for key in ('frames', 'statusCounts', 'eventCount', 'eventsBySide')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
