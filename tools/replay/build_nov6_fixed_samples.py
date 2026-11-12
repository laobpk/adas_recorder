"""Build a fixed review sample from the 11-06 commute: construction and red-light windows.

Selection is deterministic (evenly spaced non-empty candidate records per window) so the
sample can be re-created and compared later. It does not tune any model and does not
write back to the recording.
"""
import csv
import hashlib
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw

SESSION = Path('../20261106_073531')
OUT = Path('reports/20261106_commute/fixed-samples')
WINDOWS = {
    'left_construction': (997.0, 1099.0, 3),
    'right_construction': (1740.0, 1744.0, 2),
    'red_light': (356.0, 404.0, 3),
}
W, H = 1280, 720


def pick(times, start, end, count):
    inside = sorted(t for t in times if start <= t <= end)
    if not inside:
        return []
    if len(inside) <= count:
        return inside
    step = (len(inside) - 1) / (count - 1)
    return [inside[round(i * step)] for i in range(count)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    origin = int(next(csv.DictReader((SESSION / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    records = [json.loads(line) for line in (SESSION / 'cone-candidates.jsonl').read_text(encoding='utf-8').splitlines()]
    records = [r for r in records if r.get('boxes')]
    times = [(r['sensorTimestampNs'] - origin) / 1e9 for r in records]
    by_time = {round(t, 6): r for t, r in zip(times, records)}

    chosen = []
    for group, (start, end, count) in WINDOWS.items():
        for t in pick(times, start, end, count):
            chosen.append((group, round(t, 6)))
    chosen.sort(key=lambda item: item[1])

    samples = []
    with av.open(str(SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, (group, t) in enumerate(chosen, 1):
            container.seek(int(max(0.0, t - 0.1) / float(stream.time_base)), stream=stream, backward=True)
            best, delta = None, 1e9
            for frame in container.decode(stream):
                pts = float(frame.pts * stream.time_base)
                if abs(pts - t) < delta:
                    best, delta = frame, abs(pts - t)
                if pts > t + 0.07:
                    break
            if best is None or delta > 0.002:
                raise ValueError(f'frame alignment failed at {t}')
            image = best.to_ndarray(format='rgb24')
            digest = hashlib.sha256(image.tobytes()).hexdigest()
            record = by_time[t]
            boxes = []
            for box in record['boxes']:
                x1, y1, x2, y2 = box[:4]
                boxes.append({'x1': round(x1, 4), 'y1': round(y1, 4), 'x2': round(x2, 4), 'y2': round(y2, 4),
                              'score': round(box[4], 3)})
            raw = Image.fromarray(image)
            overlay = raw.copy()
            draw = ImageDraw.Draw(overlay)
            for number, box in enumerate(boxes, 1):
                rect = [box['x1'] * W, box['y1'] * H, box['x2'] * W, box['y2'] * H]
                draw.rectangle(rect, outline=(255, 170, 0), width=3)
                draw.text((rect[0], max(0, rect[1] - 14)), f'{number}:{box["score"]:.2f}', fill=(255, 235, 120))
            name = f'{index:02d}-{group}'
            raw.save(OUT / f'{name}-raw.png')
            overlay.save(OUT / f'{name}-overlay.png')
            samples.append({'id': name, 'group': group, 'sourceSeconds': t, 'ptsErrorMs': round(delta * 1000, 3),
                            'rgbSha256': digest, 'boxes': boxes, 'label': 'unlabelled', 'laneRelation': 'unknown',
                            'notes': ''})
            print('saved', name, round(t, 3), len(boxes), 'boxes', f'ptsErr={delta * 1000:.3f}ms')

    (OUT / 'labels.json').write_text(json.dumps({
        'session': '20261106_073531',
        'scope': 'fixed review sample selected from phone cone candidates; presence and category are context-labelled, not an accuracy measurement',
        'selection': {group: {'start': start, 'end': end, 'count': count} for group, (start, end, count) in WINDOWS.items()},
        'samples': samples,
    }, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
