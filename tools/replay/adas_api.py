"""On-demand ADAS frame: YOLOX objects, phone lane rows, LDW state and speed limit.

Used by the ADAS replay page so any recorded session can be scrubbed and the HUD is
computed for the frame actually on screen (about 0.2-0.4 s per request on CPU).
"""
import json
import threading
import time as clock
from pathlib import Path

import av

import build_hud
import hug_boundary as hb
import shadow_ldw as sl
import speed_limit_state

LOCK = threading.Lock()
ENGINE = None
CONE = None
CACHE = {}


def cone_detector():
    global CONE
    with LOCK:
        if CONE is None:
            from experiment_cones import ConeDetector
            CONE = ConeDetector(hb.ROOT / 'tools/replay/models/coneslayer-experiment/coneslayer-simplified.onnx')
        return CONE


def engine():
    global ENGINE
    with LOCK:
        if ENGINE is None:
            from perception import Engine
            ENGINE = Engine()
        return ENGINE


def session_data(name):
    with LOCK:
        if name in CACHE:
            return CACHE[name]
    folder = hb.ROOT.parent / name
    if not (folder / 'camera.mp4').is_file():
        raise ValueError('unknown session')
    data = {'folder': folder, 'vehicles': [], 'lanes': [], 'cones': [], 'paths': {}, 'timeline': []}
    if (folder / 'perception.jsonl').is_file():
        data['vehicles'], data['lanes'] = build_hud.load_phone(folder)
        data['paths']['perception'] = True
    cone_file = folder / 'cone-candidates.jsonl'
    if cone_file.is_file():
        import csv
        origin = int(next(csv.DictReader((folder / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
        for line in cone_file.read_text(encoding='utf-8').splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict) or not record.get('boxes'):
                continue
            data['cones'].append(((record['sensorTimestampNs'] - origin) / 1e9, record['boxes']))
        data['cones'].sort()
    data['speeds'] = sl.load_speeds()
    data['lines'], data['calibration'] = sl.load_lines()
    timeline = hb.ROOT / 'reports/20261111_speed_signs' / name / 'timeline.json'
    if timeline.is_file():
        data['timeline'] = json.loads(timeline.read_text(encoding='utf-8'))
    with LOCK:
        CACHE[name] = data
    return data


def decode(folder, time):
    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, time - 0.2) / float(stream.time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if abs(pts - time) < delta:
                best, delta = frame, abs(pts - time)
            if pts > time + 0.1:
                break
        if best is None:
            raise ValueError('no frame')
        return best.to_ndarray(format='rgb24'), float(best.pts * best.time_base)


def frame(name, time):
    started = clock.perf_counter()
    data = session_data(name)
    rgb, actual = decode(data['folder'], float(time))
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
    lane = build_hud.nearest(data['lanes'], actual)
    rows = lane[1] if lane and abs(lane[0] - actual) <= 2.5 else []
    try:
        cones = [{'box': [round(v, 4) for v in item['box']], 'score': round(item['score'], 3)}
                 for item in cone_detector().infer(rgb, 0.5)]
    except Exception:
        cone = build_hud.nearest(data['cones'], actual)
        cones = [{'box': [round(v, 4) for v in b[:4]], 'score': round(b[4], 3)}
                 for b in (cone[1] if cone and abs(cone[0] - actual) <= 2.5 else [])]
    speed = sl.speed_at(data['speeds'], actual)
    previous_lane = build_hud.nearest(data['lanes'], actual - 1.0)
    previous_rows = (previous_lane[1] if previous_lane and abs(previous_lane[0] - (actual - 1.0)) <= 2.5
                     else [])
    ldw = {}
    if rows:
        for side in sl.SIDES:
            state = sl.side_state(rows, side, data['lines'][side], speed)
            sustained = False
            if state['status'] == 'crossed' and previous_rows:
                previous = sl.side_state(previous_rows, side, data['lines'][side], speed)
                sustained = previous['status'] == 'crossed'
            ldw[side] = {'status': state['status'], 'distancePx': state['distancePx'],
                         'reason': state['reason'], 'crossedSustained': sustained}
    limit = speed_limit_state.current(data['timeline'], actual) if data['timeline'] else None
    elapsed = clock.perf_counter() - started
    return {'session': name, 'time': round(actual, 3), 'vehicles': vehicles, 'people': people,
            'lights': lights, 'cones': cones, 'lanes': rows, 'ldw': ldw, 'limit': limit,
            'calibration': data['calibration'], 'computeMs': round(elapsed * 1000)}
