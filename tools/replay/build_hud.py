"""Build a per-second HUD timeline for one session segment.

Layers: phone vehicle boxes, YOLOX pedestrians/bicycles/motorcycles and traffic lights
(with a sampled colour), phone lane runs, the fixed corridor and the LDW state per side.
Speed-limit recognition is not wired yet, so the timeline marks it as unavailable.
"""
import argparse
import csv
import json
from pathlib import Path

import av
import numpy as np

import hug_boundary as hb
import shadow_ldw as sl
import speed_limit_state as limit_state
from perception import Engine

OUT = hb.ROOT / 'reports/20261111_hud'
SESSION = hb.SESSION
CONE_MODEL = hb.ROOT / 'tools/replay/models/coneslayer-experiment/coneslayer-simplified.onnx'
CONE = None


def cone_detector():
    global CONE
    if CONE is None:
        from experiment_cones import ConeDetector
        CONE = ConeDetector(CONE_MODEL)
    return CONE
NONVEHICLE = {0: '行人', 1: '自行车', 3: '摩托车'}
LIGHT = 9


def load_phone(folder, *, keep_lane_gaps=False):
    from lane_log import parse

    origin = int(next(csv.DictReader((folder / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    vehicles, lanes = [], []
    for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or 'vehicleBoxes' not in record:
            continue
        moment = (record['sensorTimestampNs'] - origin) / 1e9
        boxes = [[round(b[0] / 640, 4), round(b[1] / 360, 4), round(b[2] / 640, 4), round(b[3] / 360, 4),
                  round(b[4], 3)] for b in record['vehicleBoxes']]
        vehicles.append((moment, boxes))
        if keep_lane_gaps:
            try:
                rows = parse(record)['rows']
            except ValueError:
                rows = []
            lanes.append((moment, rows))
        elif 'laneRows' in record:
            lanes.append((moment, record['laneRows']))
    vehicles.sort()
    lanes.sort()
    return vehicles, lanes


def nearest(records, time):
    if not records:
        return None
    return min(records, key=lambda item: abs(item[0] - time))


def light_colour(rgb, box):
    height, width = rgb.shape[:2]
    x1, y1, x2, y2 = box
    ix1, ix2 = int(x1 * width) + round((x2 - x1) * width * 0.2), int(x2 * width) - round((x2 - x1) * width * 0.2)
    iy1, iy2 = int(y1 * height) + round((y2 - y1) * height * 0.2), int(y2 * height) - round((y2 - y1) * height * 0.2)
    patch = rgb[max(0, iy1):max(1, iy2), max(0, ix1):max(1, ix2)].astype(float) / 255
    if patch.size == 0:
        return None
    pixels = patch.reshape(-1, 3)
    mask = pixels.max(1) > 0.35
    if not mask.any():
        return None
    mean = pixels[mask].mean(0)
    red, green, blue = mean
    if red > 1.35 * green and red > 1.35 * blue:
        return 'red'
    if green > 1.35 * red and green > 1.35 * blue:
        return 'green'
    if red > 1.15 * blue and green > 1.15 * blue and abs(red - green) < 0.3 * max(red, green):
        return 'yellow'
    return None


def mark_sustained(frames):
    """A red banner requires crossed on this frame and the previous one (two samples)."""
    previous = {}
    for frame in frames:
        for side, state in frame.get('ldw', {}).items():
            state['crossedSustained'] = state['status'] == 'crossed' and previous.get(side) == 'crossed'
            previous[side] = state['status']


def vote_lights(frames):
    """Drop a light colour that appears in fewer than 2 of the 5 surrounding frames."""
    colours = [frame['lights'][0]['colour'] if frame['lights'] else None for frame in frames]
    for index, frame in enumerate(frames):
        if not frame['lights']:
            continue
        window = [colours[j] for j in range(max(0, index - 2), min(len(frames), index + 3)) if colours[j]]
        if window.count(frame['lights'][0]['colour']) < 2:
            frame['lights'] = []


def load_speed_limits(out):
    path = out / 'speed-limits.json'
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, list):
        raise ValueError('speed-limits.json must be a list')
    events = []
    for item in data:
        t = float(item['t'])
        value = int(item['value'])
        if not 0 <= t <= 24 * 3600 or not 5 <= value <= 200:
            raise ValueError('invalid speed limit event')
        events.append({'t': round(t, 3), 'value': value, 'note': item.get('note', '')})
    return sorted(events, key=lambda item: item['t'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--start', type=float, default=180.0)
    parser.add_argument('--end', type=float, default=420.0)
    parser.add_argument('--hz', type=float, default=1.0)
    parser.add_argument('--out', type=Path, default=None)
    parser.add_argument('--limit-ttl', type=float, default=300.0)
    args = parser.parse_args()
    folder = hb.ROOT.parent / args.session
    out = args.out or (OUT / args.session)
    out.mkdir(parents=True, exist_ok=True)
    limits = load_speed_limits(out)
    vehicles, lanes = load_phone(folder)
    speeds = sl.load_speeds()
    lines, calibration = sl.load_lines()
    engine = Engine()

    frames = []
    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, args.start - 1.0) / float(stream.time_base)), stream=stream, backward=True)
        next_sample = args.start
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < args.start:
                continue
            if pts > args.end:
                break
            if pts < next_sample:
                continue
            next_sample += 1.0 / args.hz
            rgb = frame.to_ndarray(format='rgb24')
            objects = engine.infer_objects(rgb, 0.35)
            people = [{'label': NONVEHICLE[o['classId']], 'box': [round(v, 4) for v in o['box']], 'score': round(o['score'], 3)}
                      for o in objects if o['classId'] in NONVEHICLE]
            lights = []
            for o in objects:
                if o['classId'] != LIGHT:
                    continue
                colour = light_colour(rgb, o['box'])
                if colour:
                    lights.append({'box': [round(v, 4) for v in o['box']], 'colour': colour,
                                   'score': round(o['score'], 3)})
            phone = nearest(vehicles, pts)
            lane = nearest(lanes, pts)
            speed = sl.speed_at(speeds, pts)
            sides = {side: sl.side_state(lane[1], side, lines[side], speed) for side in sl.SIDES} if lane else {}
            cones = [{'box': [round(v, 4) for v in item['box']], 'score': round(item['score'], 3)}
                     for item in cone_detector().infer(rgb, 0.5)]
            frames.append({
                't': round(pts, 3),
                'vehicles': phone[1] if phone else [],
                'people': people,
                'lights': lights,
                'cones': cones,
                'lanes': lane[1] if lane else [],
                'corridor': {side: {'slope': round(lines[side]['slope'], 4),
                                    'intercept': round(lines[side]['intercept'], 4)} for side in sl.SIDES},
                'ldw': {side: {'status': sides[side]['status'], 'distancePx': sides[side]['distancePx'],
                               'reason': sides[side]['reason']} for side in sl.SIDES} if sides else {},
                'limit': limit_state.current(limits, pts, args.limit_ttl),
            })
    data = {'session': args.session, 'start': args.start, 'end': args.end,
            'calibration': calibration,
            'speedLimitEvents': limits,
            'limitTtlSeconds': args.limit_ttl,
            'speedLimitNote': 'speed-limit events from the OCR timeline; stale values expire after the TTL',
            'frames': frames}
    vote_lights(frames)
    mark_sustained(frames)
    (out / 'hud.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    template = (hb.ROOT / 'tools/replay/hud_template.html').read_text(encoding='utf-8')
    (out / 'index.html').write_text(template.replace('SESSION_ID', args.session), encoding='utf-8')
    print(json.dumps({'session': args.session, 'frames': len(frames),
                      'withPeople': sum(1 for f in frames if f['people']),
                      'withLights': sum(1 for f in frames if f['lights']),
                      'calibration': calibration}, ensure_ascii=False))


if __name__ == '__main__':
    main()
