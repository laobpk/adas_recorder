"""Dense (5/10 Hz) offline FCW probe on the recorded video.

Unlike the phone log (1 Hz boxes), this runs the YOLOP vehicle head on sampled video
frames, associates boxes into tracks, and estimates TTC from u = box bottom - horizon.
It also rejects laterally moving targets (crossing vehicles) before computing TTC.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

import hug_boundary as hb
from experiment_yolop_objects import Detector

OUT = hb.ROOT / 'reports/20261107_fcw_dense'
SESSION = hb.SESSION
LEFT = hb.line_from(hb.LEFT_POINTS)
RIGHT = hb.line_from(hb.RIGHT_POINTS)
HORIZON = 0.445


def in_corridor(box):
    cx = (box['x1'] + box['x2']) / 2
    y = min(max(box['y2'], 0.55), 0.86)
    return hb.at(LEFT, y) <= cx <= hb.at(RIGHT, y)


def iou(a, b):
    x1, y1 = max(a['x1'], b['x1']), max(a['y1'], b['y1'])
    x2, y2 = min(a['x2'], b['x2']), min(a['y2'], b['y2'])
    area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a['x2'] - a['x1']) * (a['y2'] - a['y1']) + (b['x2'] - b['x1']) * (b['y2'] - b['y1']) - area
    return area / max(1e-9, union)


def ttc_from(history, window_s=2.5):
    recent = [item for item in history if history[-1][0] - item[0] <= window_s]
    if len(recent) < 4:
        return None
    slopes = []
    for i in range(len(recent) - 1):
        for j in range(i + 1, len(recent)):
            dt = recent[j][0] - recent[i][0]
            if dt <= 0:
                continue
            slopes.append(np.log(recent[j][1] / recent[i][1]) / dt)
    positive = [s for s in slopes if 0.02 < s < 3.0]
    return round(1.0 / float(np.median(positive)), 2) if positive else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', type=float, required=True)
    parser.add_argument('--end', type=float, required=True)
    parser.add_argument('--hz', type=float, default=5.0)
    parser.add_argument('--threshold', type=float, default=0.35)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    detector = Detector()

    tracks = []
    rows = []
    next_track = 1
    next_sample = args.start
    with hb.av.open(str(SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, args.start - 1.0) / float(stream.time_base)), stream=stream, backward=True)
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < args.start:
                continue
            if pts > args.end:
                break
            if pts + 1e-6 < next_sample:
                continue
            next_sample += 1.0 / args.hz
            rgb = frame.to_ndarray(format='rgb24')
            objects = [obj for obj in detector.infer(rgb, args.threshold) if obj.get('classId') == 2]
            boxes = [{'x1': obj['box'][0], 'y1': obj['box'][1], 'x2': obj['box'][2], 'y2': obj['box'][3],
                      'score': obj['score']} for obj in objects]
            matched = set()
            for track in tracks:
                candidates = [(iou(track['box'], box), index) for index, box in enumerate(boxes) if index not in matched]
                if not candidates:
                    track['missed'] += 1
                    continue
                score, index = max(candidates)
                if score < 0.3:
                    track['missed'] += 1
                    continue
                matched.add(index)
                track['box'] = boxes[index]
                track['missed'] = 0
                track['age'] += 1
                u = max(1e-3, boxes[index]['y2'] - HORIZON)
                cx = (boxes[index]['x1'] + boxes[index]['x2']) / 2
                track['history'].append((pts, u, cx))
                track['history'] = [item for item in track['history'] if pts - item[0] <= 4.0]
            for index, box in enumerate(boxes):
                if index not in matched:
                    tracks.append({'id': next_track, 'box': box, 'missed': 0, 'age': 1,
                                   'history': [(pts, max(1e-3, box['y2'] - HORIZON),
                                                (box['x1'] + box['x2']) / 2)]})
                    next_track += 1
            tracks = [track for track in tracks if track['missed'] <= 2]
            leads = [track for track in tracks if track['age'] >= 4 and in_corridor(track['box'])]
            if not leads:
                continue
            lead = max(leads, key=lambda track: track['box']['y2'] - track['box']['y1'])
            ttc = ttc_from(lead['history'])
            lateral = None
            if len(lead['history']) >= 4:
                first, last = lead['history'][0], lead['history'][-1]
                dt = last[0] - first[0]
                if dt > 0:
                    lateral = abs(last[2] - first[2]) / dt
            if lateral is not None and lateral > 0.04:
                ttc = None
            box_height = lead['box']['y2'] - lead['box']['y1']
            if lead['history'][-1][1] < 0.02 or box_height < 0.03:
                ttc = None
            rows.append({'time': round(pts, 3), 'track': lead['id'], 'box': lead['box'],
                         'u': round(lead['history'][-1][1], 4),
                         'lateral': None if lateral is None else round(lateral, 3),
                         'ttc': ttc})

    events, run = [], []
    for row in rows:
        warn = row['ttc'] is not None and row['ttc'] < 3.0
        if warn:
            run.append(row)
        elif run:
            if len(run) >= 5:
                events.append({'start': run[0]['time'], 'end': run[-1]['time'], 'frames': len(run),
                               'minTtcS': min(r['ttc'] for r in run)})
            run = []
    if len(run) >= 5:
        events.append({'start': run[0]['time'], 'end': run[-1]['time'], 'frames': len(run),
                       'minTtcS': min(r['ttc'] for r in run)})

    name = f'{args.start:.0f}-{args.end:.0f}-{args.hz:.0f}hz'
    (OUT / f'{name}.jsonl').write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows), encoding='utf-8')
    summary = {'window': [args.start, args.end], 'hz': args.hz, 'samples': len(rows),
               'ttcSamples': sum(1 for r in rows if r['ttc'] is not None),
               'minTtcS': min((r['ttc'] for r in rows if r['ttc'] is not None), default=None),
               'events': events, 'eventCount': len(events)}
    (OUT / f'{name}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
