"""Experiment: can near-field rows (0.55-0.92) recover LDW UNKNOWN frames?

The phone logs only nine rows (0.50-0.82). On a sample of frames whose LDW side was
UNKNOWN, this runs the YOLOP lane head on the video frame, builds finer rows down to
0.92, and re-runs the same state logic. It measures how much UNKNOWN is a row-coverage
problem rather than a threshold problem. Offline experiment only.
"""
import argparse
import json
from pathlib import Path

import av
import numpy as np
import onnxruntime as ort

import hug_boundary as hb
import shadow_ldw as sl
from perception import letterbox

OUT = hb.ROOT / 'reports/20261108_near_rows'
ROWS = [round(0.50 + 0.03 * i, 3) for i in range(15)]  # 0.50 .. 0.92
MODEL = hb.ROOT / 'tools/replay/models/yolop-640.onnx'


def lane_rows(session, frame_rgb):
    image, transform = letterbox(frame_rgb, True)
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
        runs = []
        start = -1
        for x_index in range(width + 1):
            on = x_index < width and lane[x_index]
            if on and start < 0:
                start = x_index
            elif not on and start >= 0:
                if x_index - start >= 3:
                    runs.append([start / width, x_index / width])
                start = -1
        rows.append({'y': y, 'runs': runs})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=240)
    parser.add_argument('--every', type=int, default=6)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    phone = [json.loads(line) for line in (hb.ROOT / 'reports/20261108_ldw_state/frames.jsonl').read_text(encoding='utf-8').splitlines()]
    unknown = [frame for frame in phone if frame['status'] in ('unknown', 'partial')]
    sample = unknown[::args.every][:args.limit]
    records = dict(hb.load_rows())

    session = ort.InferenceSession(str(MODEL), providers=['CPUExecutionProvider'])
    results = []
    with av.open(str(hb.SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, frame_state in enumerate(sample):
            time = frame_state['time']
            container.seek(int(max(0.0, time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
            best, delta = None, 1e9
            for frame in container.decode(stream):
                pts = float(frame.pts * stream.time_base)
                if abs(pts - time) < delta:
                    best, delta = frame, abs(pts - time)
                if pts > time + 0.07:
                    break
            if best is None:
                continue
            rows = lane_rows(session, best.to_ndarray(format='rgb24'))
            recovered = {}
            for side in ('left', 'right'):
                before = frame_state['sides'][side]
                fit, reason = sl.fit_side(rows, sl.SIDES[side], side, row_min=0.55, row_max=0.92)
                recovered[side] = {'before': before['status'], 'beforeReason': before['reason'],
                                   'afterOk': fit is not None, 'afterReason': reason}
            results.append({'time': round(time, 3), 'sides': recovered})
            if index % 40 == 0:
                print(index, len(sample), flush=True)

    counts = {'frames': len(results), 'beforeUnknownSides': 0, 'recoveredSides': 0}
    for item in results:
        for side, value in item['sides'].items():
            if value['before'] == 'unknown':
                counts['beforeUnknownSides'] += 1
                if value['afterOk']:
                    counts['recoveredSides'] += 1
    summary = {'scope': 'offline near-row recovery experiment; not a phone build',
               'rows': ROWS, 'sample': len(results), **counts}
    (OUT / 'results.json').write_text(json.dumps({'summary': summary, 'frames': results}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
