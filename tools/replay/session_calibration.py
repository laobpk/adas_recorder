"""Manual two-point calibration for one side of a session corridor.

The page posts two clicks on a boundary line (left yellow edge or right white line);
this module turns them into a straight line, merges the other side from the existing
session file or the default, and writes calibration/sessions/<session>.json which
shadow_ldw loads automatically.
"""
import csv
import io
import json
from pathlib import Path

import av
import numpy as np
from PIL import Image

import hug_boundary as hb

PROJECT = Path(__file__).resolve().parents[2]
CALIB_DIR = PROJECT / 'calibration' / 'sessions'
DEFAULT = {'left': hb.line_from(hb.LEFT_POINTS), 'right': hb.line_from(hb.RIGHT_POINTS)}
SNAP_WINDOW = 0.08


def _lane_rows(root, name, time):
    """Phone lane rows of the nearest analysis (needs the 15-row build)."""
    folder = Path(root) / name
    perception = folder / 'perception.jsonl'
    stamps = folder / 'camera_timestamps.csv'
    if not perception.is_file() or not stamps.is_file():
        return []
    origin = int(next(csv.DictReader(stamps.open())) ['sensor_timestamp_ns'])
    best = None
    for line in perception.read_text(encoding='utf-8').splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if 'laneRows' not in record:
            continue
        moment = (record['sensorTimestampNs'] - origin) / 1e9
        distance = abs(moment - time)
        if best is None or distance < best[0]:
            best = (distance, record['laneRows'])
    if best is None or best[0] > 1.5:
        return []
    return best[1]


def _fit_selected(points, rows):
    """Two clicks select the line; the line itself is fitted through all its dashes.

    This removes the click-thickness bias: the fitted position uses the centre of every
    detected run near the clicked line, not the pixels the user happened to hit.
    """
    base = _line(points)
    collected = []
    for row in rows:
        if not 0.55 <= row['y'] <= 0.90:
            continue
        expected = base['slope'] * row['y'] + base['intercept']
        best = None
        for x1, x2 in row['runs']:
            centre = (x1 + x2) / 2
            distance = abs(centre - expected)
            if distance <= 0.06 and (best is None or distance < best[0]):
                best = (distance, centre)
        if best is not None:
            collected.append((row['y'], best[1]))
    if len({round(y, 3) for y, _ in collected}) < 3:
        return None, len(collected)
    ys = np.array([item[0] for item in collected])
    xs = np.array([item[1] for item in collected])
    slope, intercept = np.polyfit(ys, xs, 1)
    residual = float(np.abs(xs - (slope * ys + intercept)).max())
    if residual > 0.02:
        return None, len(collected)
    return {'slope': float(slope), 'intercept': float(intercept), 'residual': residual,
            'rows': int(len(collected))}, len(collected)


def _snap(points, rows):
    """Move each click to the centre of the nearest painted-line run at that row."""
    info = []
    snapped = []
    for x, y in points:
        best = None
        for row in rows:
            if abs(row['y'] - y) > 0.04:
                continue
            for x1, x2 in row['runs']:
                centre = (x1 + x2) / 2
                distance = abs(centre - x)
                if distance <= SNAP_WINDOW and (best is None or distance < best[0]):
                    best = (distance, centre, x2 - x1, row['y'])
        if best is None:
            snapped.append([x, y])
            info.append({'clicked': [x, y], 'snapped': [x, y], 'runWidth': None})
        else:
            snapped.append([best[1], best[3]])
            info.append({'clicked': [x, y], 'snapped': [best[1], best[3]], 'runWidth': round(best[2], 4), 'row': best[3]})
    return snapped, info



def _session(root, name):
    folder = (Path(root) / name).resolve()
    if not folder.is_dir() or not (folder / 'camera.mp4').is_file():
        raise ValueError('unknown session')
    return folder


def frame_jpeg(root, name, time, width=1280):
    folder = _session(root, name)
    time = float(time)
    if not 0 <= time <= 6 * 3600:
        raise ValueError('time out of range')
    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if abs(pts - time) < delta:
                best, delta = frame, abs(pts - time)
            if pts > time + 0.07:
                break
        if best is None:
            raise ValueError('no frame at that time')
        image = Image.fromarray(best.to_ndarray(format='rgb24'))
    if image.width > width:
        image = image.resize((width, round(image.height * width / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=90)
    return buffer.getvalue()


def _line(points):
    (x1, y1), (x2, y2) = points
    if abs(y2 - y1) < 1e-6:
        raise ValueError('两个点的纵坐标太接近，请选择上下分开的点')
    slope = (x2 - x1) / (y2 - y1)
    return {'slope': slope, 'intercept': x1 - slope * y1}


def _drift(line, prior):
    return round(sum(abs((line['slope'] - prior['slope']) * y + (line['intercept'] - prior['intercept']))
                     for y in hb.ROWS) / len(hb.ROWS) * 1280, 1)


def calibration_path(root, name):
    root = Path(root).resolve()
    directory = CALIB_DIR if root == PROJECT.parent.resolve() else root / 'calibration/sessions'
    return directory / f'{name}.json'


def save(root, name, payload):
    folder = _session(root, name)
    time = float(payload.get('time'))
    side = payload.get('side', 'left')
    if side not in ('left', 'right'):
        raise ValueError('side 必须是 left 或 right')
    points = payload.get('points')
    if not isinstance(points, list) or len(points) != 2:
        raise ValueError('需要两个点')
    clean = []
    for point in points:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError('点必须是 [x, y]')
        x, y = float(point[0]), float(point[1])
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError('点必须在图像范围内')
        clean.append([x, y])
    rows = _lane_rows(root, name, time)
    fitted, fit_rows = _fit_selected(clean, rows)
    line = dict(fitted) if fitted else _line(clean)
    if side == 'left' and line['slope'] >= 0:
        raise ValueError('左线在图像中应向右上方倾斜（斜率为负），这两点看起来不在左边界上')
    if side == 'right' and line['slope'] <= 0:
        raise ValueError('右线在图像中应向右下方倾斜（斜率为正），这两点看起来不在右边界上')
    line.update(sourceSeconds=round(time, 3),
                clickedPoints=[[round(x, 5), round(y, 5)] for x, y in clean],
                fitRows=fit_rows, fitApplied=fitted is not None,
                driftFromDefaultPx=_drift(line, DEFAULT[side]))

    data = {'session': name, 'source': 'manual two points + existing/default other side',
            'left': {'slope': DEFAULT['left']['slope'], 'intercept': DEFAULT['left']['intercept'],
                     'source': 'default (not re-calibrated)'},
            'right': {'slope': DEFAULT['right']['slope'], 'intercept': DEFAULT['right']['intercept'],
                      'source': 'default (not re-calibrated)'},
            'metricValidated': False,
            'notes': ['image-space only', 'manual clicks on a hug frame']}
    path = calibration_path(root, name)
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding='utf-8'))
            for key in ('left', 'right'):
                if key in existing:
                    data[key] = dict(existing[key])
        except ValueError:
            pass
    data[side] = line
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'written': str(path), 'side': side, 'line': line, 'left': data['left'], 'right': data['right']}
