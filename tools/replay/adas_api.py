"""On-demand ADAS frame for one session, with explicit source provenance.

Every layer reports the source time and age it came from. Lane/LDW data is only used
when a session-specific calibration exists and when the source record is strictly in the
past; sustained crossing requires two different source records. Nothing here is a metric
distance or a driving decision.
"""
import bisect
import json
import math
import sys
import threading
import time as clock
from pathlib import Path

import av

import build_hud
import cone_crop
import hug_boundary as hb
import shadow_ldw as sl
import speed_limit_state
import speed_limit_evidence

LOCK = threading.Lock()
ENGINE = None
CONE = None
CACHE = {}
LAST_CONE_ERROR = {'at': -1e9, 'message': ''}
LAST_CROP_ERROR = {'at': -1e9}

MAX_LANE_AGE_S = 2.5
LANE_CLOCK_TOLERANCE_S = 0.05  # sensor timestamps and video PTS differ by a few ms
MIN_SUSTAINED_GAP_S = 0.3
MAX_SUSTAINED_GAP_S = 2.5
GPS_MAX_AGE_S = 3.0
CONE_HISTORY_MAX_AGE_S = 2.5

DATA_ROOT = hb.ROOT.parent
PROJECT = hb.ROOT


def _session_folder(name, root=None):
    if not isinstance(name, str) or not name or name.startswith('.'):
        raise ValueError('invalid session id')
    if any(ch in name for ch in '/\\:'):
        raise ValueError('invalid session id')
    root = Path(root if root is not None else DATA_ROOT).resolve()
    folder = (root / name).resolve()
    if folder.parent != root:
        raise ValueError('session outside data root')
    if not (folder / 'camera.mp4').is_file():
        raise ValueError('unknown session')
    return folder


def _cache_paths(folder, name):
    artifact_root = PROJECT if folder.parent == DATA_ROOT.resolve() else folder.parent
    signs = artifact_root / 'reports/20261111_speed_signs' / name
    return {
        'gps': folder / 'gps.csv',
        'timestamps': folder / 'camera_timestamps.csv',
        'perception': folder / 'perception.jsonl',
        'cones': folder / 'cone-candidates.jsonl',
        'calibration': artifact_root / 'calibration/sessions' / f'{name}.json',
        'timeline': signs / 'timeline.json',
        'fast_timeline': signs / 'fast_timeline.json',
    }


def _signature(paths):
    """Cheap file version for cache invalidation; small config files are hashed."""
    import hashlib
    signature = {}
    for key, path in paths.items():
        try:
            stat = path.stat()
        except OSError:
            signature[key] = None
            continue
        if key in ('calibration', 'timeline', 'fast_timeline'):
            signature[key] = (stat.st_mtime_ns, stat.st_size,
                              hashlib.sha256(path.read_bytes()).hexdigest()[:16])
        else:
            signature[key] = (stat.st_mtime_ns, stat.st_size)
    return signature


def cone_detector():
    global CONE
    with LOCK:
        if CONE is None:
            from experiment_cones import ConeDetector
            CONE = ConeDetector(PROJECT / 'tools/replay/models/coneslayer-experiment/coneslayer-simplified.onnx')
        return CONE


def engine():
    global ENGINE
    with LOCK:
        if ENGINE is None:
            from perception import Engine
            ENGINE = Engine()
        return ENGINE


def _load_cones(folder):
    """Keep every record, including empty ones, so an empty frame is not mistaken for a gap."""
    path = folder / 'cone-candidates.jsonl'
    if not path.is_file():
        return []
    import csv
    origin = int(next(csv.DictReader((folder / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    records = []
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or not isinstance(record.get('boxes'), list):
            continue
        records.append(((record['sensorTimestampNs'] - origin) / 1e9, record['boxes']))
    records.sort()
    return records


def _load_lines(path):
    """Session calibration only; the ADAS page must not present the default corridor as measured."""
    if not path.is_file():
        return None, 'default'
    data = json.loads(path.read_text(encoding='utf-8'))
    return {'left': data['left'], 'right': data['right']}, 'session'


def session_data(name, root=None):
    folder = _session_folder(name, root)
    paths = _cache_paths(folder, name)
    signature = _signature(paths)
    with LOCK:
        entry = CACHE.get(folder)
        if entry is not None and entry['signature'] == signature:
            return entry['data']
    vehicles, lanes = [], []
    has_timestamps = paths['timestamps'].is_file()
    if has_timestamps and paths['perception'].is_file():
        vehicles, lanes = build_hud.load_phone(folder, keep_lane_gaps=True)
    fixes = sl.load_speeds(folder, with_fix_time=True) if has_timestamps else []
    lines, calibration_source = _load_lines(paths['calibration'])
    timelines = {key: json.loads(paths[key].read_text(encoding='utf-8-sig'))
                 for key in ('timeline', 'fast_timeline') if paths[key].is_file()}
    data = {
        'folder': folder,
        'vehicles': vehicles,
        'lanes': lanes,
        'lane_times': [item[0] for item in lanes],
        'cones': _load_cones(folder) if has_timestamps else [],
        'speeds': [(arrival, value) for arrival, value, _ in fixes],
        'speed_times': [arrival for arrival, _, _ in fixes],
        'speed_values': [value for _, value, _ in fixes],
        'fix_times': [fix for _, _, fix in fixes],
        'lines': lines if calibration_source == 'session' else None,
        'calibration': calibration_source,
        'timeline': timelines.get('timeline', []),
        'fast_timeline': timelines.get('fast_timeline', []),
    }
    with LOCK:
        CACHE[folder] = {'signature': signature, 'data': data}
    return data


def decode(folder, time):
    if not math.isfinite(time):
        raise ValueError('invalid time')
    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        duration = float(stream.duration * stream.time_base) if stream.duration else None
        if duration is not None and not 0 <= time <= duration + 1.0:
            raise ValueError('time outside recording')
        container.seek(int(max(0.0, time - 0.2) / float(stream.time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if abs(pts - time) < delta:
                best, delta = frame, abs(pts - time)
            if pts > time + 0.1:
                break
        if best is None:
            raise ValueError('no frame at that time')
        return best.to_ndarray(format='rgb24'), float(best.pts * best.time_base)


def speed_sample(times, values, time, max_age=GPS_MAX_AGE_S, *, fix_times=None):
    index = bisect.bisect_right(times, time) - 1
    if index < 0:
        return None, {'status': 'unavailable', 'reason': 'no_sample_before'}
    sample_time = times[index]
    value = values[index]
    fix_time = sample_time if fix_times is None else fix_times[index]
    age = time - fix_time
    if not math.isfinite(fix_time) or fix_time > sample_time:
        return None, {'status': 'unavailable', 'reason': 'invalid_fix_time'}
    if not math.isfinite(value) or value < 0:
        return None, {'status': 'unavailable', 'reason': 'invalid_value',
                      'sourceTime': round(sample_time, 3), 'age': round(age, 3)}
    if age > max_age:
        return None, {'status': 'unavailable', 'reason': 'stale',
                      'sourceTime': round(sample_time, 3), 'age': round(age, 3)}
    return {'value': value, 'sourceTime': round(sample_time, 3), 'age': round(age, 3),
            'fixTime': round(fix_time, 3), 'status': 'ok'}, None


def _latest_before(records, times, target, max_age):
    index = bisect.bisect_right(times, target) - 1
    if index < 0:
        return None, None
    age = target - times[index]
    if age > max_age:
        return None, age
    return records[index], age


def lane_pair(times, actual):
    """Indices (current, previous) of two distinct past lane records, or None.

    The previous record must be strictly earlier by MIN_SUSTAINED_GAP_S and within
    MAX_SUSTAINED_GAP_S, so a single record can never be counted twice and a gap
    cannot bridge a sustained crossing.
    """
    index = bisect.bisect_right(times, actual + LANE_CLOCK_TOLERANCE_S) - 1
    if index < 0:
        return None, None
    delta = actual - times[index]
    if delta > MAX_LANE_AGE_S or delta < -LANE_CLOCK_TOLERANCE_S:
        return None, None
    if index == 0:
        return index, None
    previous_index = index - 1
    gap = times[index] - times[previous_index]
    if not MIN_SUSTAINED_GAP_S <= gap <= MAX_SUSTAINED_GAP_S:
        return index, None
    return index, previous_index


def ldw_sides(rows, previous_rows, lines, speed, previous_speed):
    sides = {}
    for side in sl.SIDES:
        state = sl.side_state(rows, side, lines[side], speed)
        sustained = False
        if state['status'] == 'crossed' and previous_rows is not None:
            previous = sl.side_state(previous_rows, side, lines[side], previous_speed)
            sustained = previous['status'] == 'crossed'
        sides[side] = {'status': state['status'], 'distancePx': state['distancePx'],
                       'reason': state['reason'], 'crossedSustained': sustained}
    return sides


def _cone_state(data, rgb, actual):
    """Return (cones, status, source, error). status: valid_nonempty/valid_empty/history/unavailable."""
    try:
        raw = cone_detector().infer(rgb, cone_crop.THRESHOLD)
        cones = [{'box': item['box'], 'score': item['score']} for item in raw]
        return cones, ('valid_nonempty' if cones else 'valid_empty'), {'kind': 'live'}, None
    except Exception as error:  # kept explicit: a model failure is not an empty frame
        now = clock.monotonic()
        if now - LAST_CONE_ERROR['at'] > 30:
            LAST_CONE_ERROR['at'] = now
            LAST_CONE_ERROR['message'] = f'{type(error).__name__}: {error}'
            print(f'cone model unavailable: {LAST_CONE_ERROR["message"]}', file=sys.stderr)
        record, age = _latest_before(data['cones'], [item[0] for item in data['cones']],
                                     actual, CONE_HISTORY_MAX_AGE_S)
        if record is None:
            return [], 'unavailable', {'kind': 'live', 'error': type(error).__name__}, error
        boxes = record[1]
        cones = [{'box': [round(v, 4) for v in box[:4]], 'score': round(box[4], 3)} for box in boxes]
        return cones, ('history' if cones else 'history_empty'), {
            'kind': 'history', 'sourceTime': round(record[0], 3), 'age': round(age, 3)
        }, error


def _format_cones(cones):
    return [{'box': [round(v, 4) for v in item['box']], 'score': round(item['score'], 3)}
            for item in cones]


def _cone_supplement(rgb, actual, baseline, status):
    if status not in ('valid_nonempty', 'valid_empty'):
        return {'status': 'baseline_unavailable', 'boxes': []}
    try:
        result = cone_crop.detect(cone_detector(), rgb, baseline)
    except Exception as error:
        now = clock.monotonic()
        if now - LAST_CROP_ERROR['at'] > 30:
            LAST_CROP_ERROR['at'] = now
            print(f'cone crop unavailable: {type(error).__name__}: {error}', file=sys.stderr)
        return {'status': 'unavailable', 'boxes': []}
    return {'status': 'observed', 'sourceTime': round(actual, 6),
            'boxes': _format_cones(result['additions']), 'extraMs': round(result['extraMs'], 1)}


def frame(name, time, *, root=None, cone_supplement=False):
    started = clock.perf_counter()
    requested = float(time)
    data = session_data(name, root)
    rgb, actual = decode(data['folder'], requested)

    objects = engine().infer_objects(rgb, 0.35)
    vehicles = [{'label': '机动车', 'box': [round(v, 4) for v in o['box']], 'score': round(o['score'], 3)}
                for o in objects if o['classId'] in (2, 5, 7)]
    people = [{'label': build_hud.NONVEHICLE[o['classId']], 'box': [round(v, 4) for v in o['box']],
               'score': round(o['score'], 3)} for o in objects if o['classId'] in build_hud.NONVEHICLE]
    lights = []
    for o in objects:
        if o['classId'] != build_hud.LIGHT:
            continue
        colour = build_hud.light_colour(rgb, o['box'])
        if colour:
            lights.append({'box': [round(v, 4) for v in o['box']], 'colour': colour, 'score': round(o['score'], 3)})

    lane_index, previous_index = lane_pair(data['lane_times'], actual)
    lane_record = data['lanes'][lane_index] if lane_index is not None else None
    lane_age = actual - lane_record[0] if lane_record is not None else None
    rows = lane_record[1] if lane_record else []
    lanes_source = {'status': 'ok' if lane_record else 'unavailable',
                    'sourceTime': round(lane_record[0], 3) if lane_record else None,
                    'age': round(max(0.0, lane_age), 3) if lane_age is not None else None,
                    'offsetMs': round((lane_record[0] - actual) * 1000, 1) if lane_record else None}

    def gps_at(source_time):
        return speed_sample(data['speed_times'], data['speed_values'], source_time,
                            fix_times=data['fix_times'])

    speed, gps_error = gps_at(actual)

    previous_rows = None
    previous_speed = None
    sustained_source = None
    if lane_record is not None:
        if previous_index is not None:
            previous_record = data['lanes'][previous_index]
            previous_rows = previous_record[1]
            previous_speed, _ = gps_at(previous_record[0])
            sustained_source = {'sourceTime': round(previous_record[0], 3),
                                'gap': round(lane_record[0] - previous_record[0], 3)}
        else:
            sustained_source = {'status': 'unavailable', 'reason': 'no_distinct_previous_record'}

    if data['lines'] is None:
        ldw = {side: {'status': 'unknown', 'distancePx': None, 'reason': 'calibration_unavailable',
                      'crossedSustained': False} for side in sl.SIDES}
        ldw_source = {'status': 'unavailable', 'reason': 'calibration_unavailable'}
    elif lane_record is None:
        ldw = {side: {'status': 'unknown', 'distancePx': None, 'reason': 'lane_data_unavailable',
                      'crossedSustained': False} for side in sl.SIDES}
        ldw_source = {'status': 'unavailable', 'reason': lanes_source['status']}
    else:
        lane_speed, _ = gps_at(lane_record[0])
        speed_for_ldw = lane_speed['value'] if lane_speed else None
        previous_speed_value = previous_speed['value'] if previous_speed else None
        ldw = ldw_sides(rows, previous_rows, data['lines'], speed_for_ldw, previous_speed_value)
        for side in ldw:
            ldw[side]['sourceTime'] = lanes_source['sourceTime']
            ldw[side]['age'] = lanes_source['age']
        ldw_source = dict(lanes_source, gps=lane_speed)

    cones, cone_status, cone_source, cone_error = _cone_state(data, rgb, actual)

    crop = _cone_supplement(rgb, actual, cones, cone_status) if cone_supplement else None

    limit = speed_limit_state.current(data['timeline'], actual) if data['timeline'] else None

    limit_evidence = speed_limit_evidence.for_replay(data['fast_timeline'], data['timeline'], actual)

    elapsed = clock.perf_counter() - started
    return {
        'session': name,
        'requestedTime': round(requested, 3),
        'time': round(actual, 3),
        'timing': {'requestedTime': round(requested, 3), 'decodedPts': round(actual, 3),
                   'decodeDelta': round(actual - requested, 3)},
        'vehicles': vehicles,
        'people': people,
        'lights': lights,
        'cones': _format_cones(cones),
        **({'coneSupplement': crop} if crop is not None else {}),
        'coneStatus': cone_status,
        'coneSource': cone_source,
        'coneError': LAST_CONE_ERROR['message'] if cone_error is not None else None,
        'lanes': rows,
        'lanesSource': lanes_source,
        'ldw': ldw,
        'ldwSource': {'lanes': ldw_source, 'sustainedPrevious': sustained_source},
        'gps': (speed if speed else {'status': 'unavailable', 'reason': gps_error['reason']
                                     if gps_error else 'unavailable'}),
        'limit': limit,
        'limitEvidence': limit_evidence,
        'calibration': data['calibration'],
        'computeMs': round(elapsed * 1000),
    }
