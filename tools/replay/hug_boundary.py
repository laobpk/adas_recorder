"""Fixed tire-edge corridor from the two confirmed hug events.

Boundaries are seeded from the frames the user identified:
- left hug (209.577 s): the yellow left edge line, points read from the frame;
- right hug (336.684 s): the white dashed line the right tire was on, from laneRows.

A normal frame is "inside" when the nearest lane line left of the left boundary is
still left of it and the nearest line right of the right boundary is still right of
it. Zero margin: the user reported the tire outer edge exactly on the line.

Image-space operational definition for one mount; not metric.
"""
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import av

ROOT = Path(__file__).resolve().parents[2]
SESSION = ROOT.parent / '20261106_073531'
OUT = ROOT / 'reports/20261106_commute/hug-boundary'
ROWS = (0.62, 0.80)
SAMPLE_STEP = 6.0
HUG = {'left': (205.0, 215.0), 'right': (330.0, 342.0)}

# (y, x) points read from the confirmed hug frames; x is normalised image width.
LEFT_POINTS = [(0.826, 0.336), (0.653, 0.394)]
RIGHT_POINTS = [(0.581, 0.546), (0.661, 0.590)]


def line_from(points):
    ys = np.array([p[0] for p in points])
    xs = np.array([p[1] for p in points])
    slope, intercept = np.polyfit(ys, xs, 1)
    return {'slope': float(slope), 'intercept': float(intercept), 'points': points}


def at(line, y):
    return line['slope'] * y + line['intercept']


def load_rows():
    origin = int(next(csv.DictReader((SESSION / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    records = []
    for line in (SESSION / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and 'laneRows' in record:
            records.append(((record['sensorTimestampNs'] - origin) / 1e9, record['laneRows']))
    records.sort()
    return records


def run_centers(rows, y, tolerance=0.02):
    near = [row for row in rows if row['runs'] and abs(row['y'] - y) <= tolerance]
    if not near:
        return []
    row = min(near, key=lambda r: abs(r['y'] - y))
    return sorted((x1 + x2) / 2 for x1, x2 in row['runs'])


def observed_line(rows, boundary, ymin=0.58, ymax=0.84, tolerance=0.12):
    """Merge the dashes visible in one frame into a single line near the boundary."""
    points = []
    for row in rows:
        if not (ymin <= row['y'] <= ymax):
            continue
        for x1, x2 in row['runs']:
            center = (x1 + x2) / 2
            if abs(center - at(boundary, row['y'])) <= tolerance:
                points.append((row['y'], center))
    if len(points) < 2:
        return None
    ys = np.array([p[0] for p in points])
    xs = np.array([p[1] for p in points])
    slope, intercept = np.polyfit(ys, xs, 1)
    residual = float(np.abs(xs - (slope * ys + intercept)).max())
    if residual > 0.02:
        return None
    return {'slope': float(slope), 'intercept': float(intercept), 'points': len(points), 'residual': residual}


def row_based(rows, left, right):
    """Fallback when a frame has too few dashes to fit: compare at the two rows."""
    verdict = True
    known = False
    for y in ROWS:
        centers = run_centers(rows, y)
        if len(centers) < 3:
            continue
        left_boundary = at(left, y)
        right_boundary = at(right, y)
        left_pool = [c for c in centers if c <= left_boundary]
        right_pool = [c for c in centers if c >= right_boundary]
        known = True
        if not left_pool or not right_pool:
            verdict = False
            continue
        left_line = max(left_pool)
        right_line = min(right_pool)
        if not 0.06 <= right_line - left_line <= 0.40:
            continue
        if left_line > left_boundary or right_line < right_boundary:
            verdict = False
    return verdict if known else None


def evaluate(records, left, right):
    inside_frames = outside_frames = unknown = 0
    margins_left, margins_right = [], []
    last = -1e9
    for time, rows in records:
        if time - last < SAMPLE_STEP:
            continue
        last = time
        if any(start <= time <= end for start, end in HUG.values()):
            continue
        left_fit = observed_line(rows, left)
        right_fit = observed_line(rows, right)
        verdict = None
        if left_fit is not None and right_fit is not None:
            verdict = True
            for y in ROWS:
                left_distance = (at(left, y) - at(left_fit, y)) * 1280
                right_distance = (at(right_fit, y) - at(right, y)) * 1280
                margins_left.append(left_distance)
                margins_right.append(right_distance)
                if left_distance < 0 or right_distance < 0:
                    verdict = False
        else:
            verdict = row_based(rows, left, right)
        if verdict is None:
            unknown += 1
        elif verdict:
            inside_frames += 1
        else:
            outside_frames += 1
    return {'inside': inside_frames, 'outside': outside_frames, 'unknown': unknown,
            'insideRatio': round(inside_frames / max(1, inside_frames + outside_frames), 3),
            'marginPx': {'leftMedian': round(float(np.median(margins_left)), 1) if margins_left else None,
                         'rightMedian': round(float(np.median(margins_right)), 1) if margins_right else None,
                         'leftP10': round(float(np.percentile(margins_left, 10)), 1) if margins_left else None,
                         'rightP10': round(float(np.percentile(margins_right, 10)), 1) if margins_right else None}}


def draw_overlays(records, left, right, times=(1000.0, 1300.0, 1700.0)):
    picked = list(times)
    with av.open(str(SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, time in enumerate(picked, 1):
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
            draw = ImageDraw.Draw(image)
            for y in np.arange(0.58, 0.84, 0.01):
                draw.ellipse([at(left, y) * 1280 - 3, y * 720 - 3, at(left, y) * 1280 + 3, y * 720 + 3], fill=(0, 255, 0))
                draw.ellipse([at(right, y) * 1280 - 3, y * 720 - 3, at(right, y) * 1280 + 3, y * 720 + 3], fill=(255, 0, 255))
            image.save(OUT / f'normal-{index}-{time:.1f}.png')
            print('saved', OUT / f'normal-{index}-{time:.1f}.png')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = load_rows()
    left = line_from(LEFT_POINTS)
    right = line_from(RIGHT_POINTS)
    result = evaluate(records, left, right)
    summary = {
        'scope': 'image-space tire-edge corridor from two confirmed hug frames; not metric',
        'leftBoundary': left, 'rightBoundary': right,
        'boundaryPoints': {'left': LEFT_POINTS, 'right': RIGHT_POINTS},
        'rows': list(ROWS), 'marginPx': 0,
        'normalFrames': result['inside'] + result['outside'],
        'inside': result['inside'], 'outside': result['outside'], 'unknown': result['unknown'],
        'insideRatio': result['insideRatio'], 'margins': result['marginPx'],
        'caveats': ['hug events are on different roads; lane width changes clearance, not the inside/outside sign',
                    'day-to-day mount pose may shift the boundary by a few pixels',
                    'a yawed car or a curve breaks the straight-line assumption',
                    'dashed line gaps can hide the right boundary',
                    'zero margin assumes outer edge exactly on the line',
                    'line identity can switch between frames when multiple lines are present'],
    }
    (OUT / 'result.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    draw_overlays(records, left, right)


if __name__ == '__main__':
    main()
