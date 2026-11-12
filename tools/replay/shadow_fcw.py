"""Shadow FCW / following monitor on recorded vehicle boxes.

Monocular TTC from the bounding-box height growth: for a vehicle of unknown size,
TTC ~= 1 / (d ln h / dt), which is scale invariant. The lead is the largest box whose
bottom centre lies inside the fixed tire-edge corridor. Offline observation only.
"""
import csv
import json
from pathlib import Path

import numpy as np

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261107_fcw_shadow'
SESSION = hb.SESSION
TTC_WARN_S = 3.0
TTC_HISTORY = 4
MIN_FRAMES = 2
MERGE_GAP_S = 2.0
LEFT = hb.line_from(hb.LEFT_POINTS)
RIGHT = hb.line_from(hb.RIGHT_POINTS)


def load_records():
    origin = int(next(csv.DictReader((SESSION / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    records = []
    for line in (SESSION / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or 'vehicleBoxes' not in record:
            continue
        boxes = []
        for box in record['vehicleBoxes']:
            x1, y1, x2, y2, score = box
            boxes.append({'x1': x1 / 640, 'y1': y1 / 360, 'x2': x2 / 640, 'y2': y2 / 360, 'score': score})
        records.append({'time': (record['sensorTimestampNs'] - origin) / 1e9, 'boxes': boxes})
    records.sort(key=lambda r: r['time'])
    return records


def in_corridor(box):
    cx = (box['x1'] + box['x2']) / 2
    y = min(max(box['y2'], 0.55), 0.86)
    return hb.at(LEFT, y) <= cx <= hb.at(RIGHT, y)


def pick_lead(boxes, previous):
    candidates = [b for b in boxes if in_corridor(b) and b['y2'] - b['y1'] > 0.01]
    if not candidates:
        return None
    if previous is not None:
        best = max(candidates, key=lambda b: iou(b, previous))
        if iou(best, previous) > 0.1:
            return best
    return max(candidates, key=lambda b: b['y2'] - b['y1'])


def iou(a, b):
    x1, y1 = max(a['x1'], b['x1']), max(a['y1'], b['y1'])
    x2, y2 = min(a['x2'], b['x2']), min(a['y2'], b['y2'])
    area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a['x2'] - a['x1']) * (a['y2'] - a['y1']) + (b['x2'] - b['x1']) * (b['y2'] - b['y1']) - area
    return area / max(1e-9, union)


def compute_ttc(frames):
    """Median of pairwise log-slopes of u = box bottom - horizon.

    A 25% frame-to-frame gate would reject every real closure with TTC <= 5 s
    (u grows by 1/(T-1) per second), so the gate only removes physically
    impossible jumps (>300% growth or >50% shrink) and target switches.
    """
    history = []
    previous = None
    for frame in frames:
        lead = frame['lead']
        if lead is None:
            history = []
            previous = None
            frame['ttc'] = None
            continue
        switched = previous is not None and iou(previous, lead) < 0.05
        if switched:
            history = []
        u = max(1e-3, lead['y2'] - 0.445)
        if history:
            growth = u / history[-1][1] - 1
            if growth > 3.0 or growth < -0.5:
                history = []
        history.append((frame['time'], u))
        if len(history) > 6:
            history.pop(0)
        previous = lead
        if len(history) < 3:
            frame['ttc'] = None
            continue
        slopes = []
        for i in range(len(history) - 1):
            for j in range(i + 1, len(history)):
                dt = history[j][0] - history[i][0]
                if dt <= 0:
                    continue
                slopes.append(np.log(history[j][1] / history[i][1]) / dt)
        positive = [s for s in slopes if 0.02 < s < 2.0]
        frame['ttc'] = round(1.0 / float(np.median(positive)), 2) if positive else None


def build_events(frames):
    events, run = [], []
    for frame in frames:
        warn = frame['ttc'] is not None and frame['ttc'] < TTC_WARN_S
        if warn:
            run.append(frame)
        elif run:
            if len(run) >= MIN_FRAMES:
                events.append(make_event(run))
            run = []
    if len(run) >= MIN_FRAMES:
        events.append(make_event(run))
    merged = []
    for event in events:
        if merged and event['start'] - merged[-1]['end'] <= MERGE_GAP_S:
            merged[-1]['end'] = event['end']
            merged[-1]['minTtcS'] = min(merged[-1]['minTtcS'], event['minTtcS'])
        else:
            merged.append(event)
    return merged


def make_event(run):
    return {'start': round(run[0]['time'], 3), 'end': round(run[-1]['time'], 3),
            'frames': len(run), 'minTtcS': min(f['ttc'] for f in run)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = load_records()
    frames = []
    previous = None
    for record in records:
        lead = pick_lead(record['boxes'], previous)
        previous = lead
        frames.append({'time': round(record['time'], 3), 'lead': lead, 'ttc': None})
    compute_ttc(frames)
    events = build_events(frames)
    (OUT / 'frames.jsonl').write_text('\n'.join(json.dumps(f, ensure_ascii=False) for f in frames), encoding='utf-8')
    summary = {
        'scope': 'offline shadow FCW/TTC from box height growth; image-space; no control',
        'warnTtcS': TTC_WARN_S, 'minFrames': MIN_FRAMES,
        'frames': len(frames),
        'framesWithLead': sum(1 for f in frames if f['lead'] is not None),
        'framesWithTtc': sum(1 for f in frames if f['ttc'] is not None),
        'eventCount': len(events), 'events': events,
    }
    (OUT / 'events.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: summary[key] for key in ('frames', 'framesWithLead', 'framesWithTtc', 'eventCount')}, ensure_ascii=False))
    for event in events[:15]:
        print(round(event['start'], 1), event['frames'], 'frames', event['minTtcS'], 's')


if __name__ == '__main__':
    main()
