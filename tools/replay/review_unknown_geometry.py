"""Render the unknown_geometry LDW events for manual review."""
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw
import numpy as np

import hug_boundary as hb
import shadow_ldw as sl

OUT = hb.ROOT / 'reports/20261108_scenarios/unknown-geometry'
CONSTRUCTION = [(997.0, 1099.0), (1740.0, 1744.0)]
CURVE_RATE = 0.15
STRAIGHT_RATE = 0.05


def rate_at(series, index):
    time, _, right = series[index]
    for back in range(index - 1, max(-1, index - 6), -1):
        previous_time, _, previous_right = series[back]
        if right is None or previous_right is None:
            continue
        dt = time - previous_time
        if dt > 0:
            return abs(right - previous_right) / dt
    return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = hb.load_rows()
    state = {frame['time']: frame for frame in
             (json.loads(line) for line in (hb.ROOT / 'reports/20261108_ldw_state/frames.jsonl').read_text(encoding='utf-8').splitlines())}
    events = json.loads((hb.ROOT / 'reports/20261108_ldw_state/events.json').read_text(encoding='utf-8'))['events']
    series = []
    for time, rows in records:
        right_fit, _ = sl.fit_side(rows, sl.SIDES['right'], 'right')
        left_fit, _ = sl.fit_side(rows, sl.SIDES['left'], 'left')
        series.append((time, left_fit['slope'] if left_fit else None, right_fit['slope'] if right_fit else None))

    scenes = {}
    for index, (time, left_slope, right_slope) in enumerate(series):
        if any(start <= time <= end for start, end in CONSTRUCTION):
            scene = 'construction'
        elif right_slope is None and left_slope is None:
            scene = 'no_line'
        else:
            value = rate_at(series, index)
            scene = ('unknown_geometry' if value is None else
                     'curve' if value >= CURVE_RATE else
                     'straight' if value <= STRAIGHT_RATE else 'transition')
        scenes[round(time, 3)] = scene

    selected = []
    for event in events:
        nearest = min(scenes, key=lambda time: abs(time - event['start']))
        if scenes[nearest] == 'unknown_geometry':
            selected.append(event)

    rendered = []
    with av.open(str(hb.SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, event in enumerate(selected, 1):
            time = event['start']
            _, rows = min(records, key=lambda item: abs(item[0] - time))
            fit_left, _ = sl.fit_side(rows, sl.SIDES['left'], 'left')
            fit_right, _ = sl.fit_side(rows, sl.SIDES['right'], 'right')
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
            image = Image.fromarray(best.to_ndarray(format='rgb24'))
            drawer = ImageDraw.Draw(image)
            for y in np.arange(0.58, 0.84, 0.01):
                drawer.ellipse([hb.at(sl.SIDES['left'], y) * 1280 - 3, y * 720 - 3,
                                hb.at(sl.SIDES['left'], y) * 1280 + 3, y * 720 + 3], fill=(0, 255, 0))
                drawer.ellipse([hb.at(sl.SIDES['right'], y) * 1280 - 3, y * 720 - 3,
                                hb.at(sl.SIDES['right'], y) * 1280 + 3, y * 720 + 3], fill=(255, 0, 255))
                if fit_left:
                    drawer.ellipse([hb.at(fit_left, y) * 1280 - 3, y * 720 - 3,
                                    hb.at(fit_left, y) * 1280 + 3, y * 720 + 3], fill=(255, 220, 0))
                if fit_right:
                    drawer.ellipse([hb.at(fit_right, y) * 1280 - 3, y * 720 - 3,
                                    hb.at(fit_right, y) * 1280 + 3, y * 720 + 3], fill=(0, 200, 255))
            name = f'{index:02d}-{event["side"]}-{time:.1f}.png'
            image.save(OUT / name)
            rendered.append({'id': index, 'side': event['side'], 'time': time,
                             'frames': event['frames'], 'minDistancePx': event['minDistancePx'],
                             'image': name})
    (OUT / 'events.json').write_text(json.dumps({'events': rendered}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(rendered)} events rendered')


if __name__ == '__main__':
    main()
