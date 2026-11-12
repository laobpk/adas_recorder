"""Independent validation of the fixed corridor and gates on another session.

The 11-06 session produced the corridor and all tuning so far; this runs the same state
machine on 2026-11-04 frames (PC lane head, since that build logged no lane rows).
Two windows: highway and toll plaza (no lane markings).
"""
import argparse
import csv
import json
from pathlib import Path

import av
import numpy as np
import onnxruntime as ort
from PIL import Image

import hug_boundary as hb
import shadow_ldw as sl
from perception import letterbox

ROOT = hb.ROOT
OUT = ROOT / 'reports/20261108_corridor_validation'
ROWS = [round(0.50 + 0.03 * i, 3) for i in range(15)]
MODEL = ROOT / 'tools/replay/models/yolop-640.onnx'


def load_speeds(session):
    origin = int(next(csv.DictReader((session / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    speeds = []
    path = session / 'gps.csv'
    if path.is_file():
        for row in csv.DictReader(path.open(encoding='utf-8')):
            try:
                speeds.append(((int(row['elapsed_ns']) - origin) / 1e9, float(row['speed_mps'])))
            except (KeyError, ValueError):
                continue
    speeds.sort()
    return speeds


def lane_rows(session, rgb):
    image, transform = letterbox(rgb, True)
    x = (image / 255 - np.array([.485, .456, .406], np.float32)) / np.array([.229, .224, .225], np.float32)
    raw = session.run(['lane_line_seg'], {session.get_inputs()[0].name: np.ascontiguousarray(x.transpose(2, 0, 1)[None])})[0]
    _, left, top, width, height = transform
    mask = raw[0, 1, top:top + height, left:left + width]
    background = raw[0, 0, top:top + height, left:left + width]
    rows = []
    for y in ROWS:
        row = int(round(y * height)) - 1
        if row < 0 or row >= height:
            continue
        lane = mask[row] > background[row]
        runs, start = [], -1
        for index in range(width + 1):
            on = index < width and lane[index]
            if on and start < 0:
                start = index
            elif not on and start >= 0:
                if index - start >= 3:
                    runs.append([start / width, index / width])
                start = -1
        rows.append({'y': y, 'runs': runs})
    return rows


def run_window(session_dir, model, speeds, start, end, label):
    records = []
    frames = []
    with av.open(str(session_dir / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, start - 1.0) / float(stream.time_base)), stream=stream, backward=True)
        next_sample = start
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < start:
                continue
            if pts > end:
                break
            if pts < next_sample:
                continue
            next_sample += 1.0
            rows = lane_rows(model, frame.to_ndarray(format='rgb24'))
            speed = sl.speed_at(speeds, pts)
            sides = {side: sl.side_state(rows, side, sl.SIDES[side], speed) for side in sl.SIDES}
            record = {'time': round(pts, 3), 'speed': None if speed is None else round(speed, 2),
                      'distance': {side: sides[side]['distancePx'] for side in sl.SIDES},
                      'sides': sides, 'status': sl.frame_status(sides)}
            records.append(record)
    events = sl.build_events(records)
    statuses, reasons = {}, {}
    for record in records:
        statuses[record['status']] = statuses.get(record['status'], 0) + 1
        for side in sl.SIDES:
            key = f"{side}:{record['sides'][side]['reason']}"
            reasons[key] = reasons.get(key, 0) + 1
    summary = {'label': label, 'window': [start, end], 'frames': len(records),
               'status': statuses, 'reasons': reasons, 'events': events, 'eventCount': len(events)}
    (OUT / f'{label}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261104_073801')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    session_dir = ROOT.parent / args.session
    if not session_dir.is_dir():
        raise SystemExit(f'missing session {session_dir}')
    speeds = load_speeds(session_dir)
    model = ort.InferenceSession(str(MODEL), providers=['CPUExecutionProvider'])
    results = []
    for start, end, label in ((600.0, 780.0, 'highway'), (2850.0, 2910.0, 'toll')):
        result = run_window(session_dir, model, speeds, start, end, label)
        print(json.dumps({key: result[key] for key in ('label', 'frames', 'status', 'eventCount')}, ensure_ascii=False))
        results.append(result)
    (OUT / 'summary.json').write_text(json.dumps({'session': args.session, 'windows': results}, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
