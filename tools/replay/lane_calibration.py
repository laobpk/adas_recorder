"""Exploratory lane line geometry, not an intrinsic or metric calibration.

WARNING: line intersection is the road vanishing point, not the camera principal
point. Returned height/offset values are legacy simplified-model estimates under
unverified pose, intrinsic and lane-width assumptions. metricValidated is false.

Flat-road pinhole model, camera at height h looking forward:
    x(y) = cx + (X/h) * (H/W) * (y - cy)
so the lane width in normalized x is  w(y) = (W_lane/h) * (H/W) * (y - cy)
and the lane centre line is           m(y) = cx - (d/h) * (H/W) * (y - cy)

Fitting the width line gives the horizon (w = 0 row) and k; fitting the centre line
gives the camera lateral offset d and the principal point cx. The human-drawn
boundaries from the corridor check are the first input; a hug-the-line recording can
later validate d independently through the known vehicle width.
"""
import argparse
import json
import statistics
import math
from pathlib import Path

IMAGE_WIDTH = 1280
IMAGE_HEIGHT = 720


def line_of(points):
    (x1, y1), (x2, y2) = points
    slope = (x2 - x1) / (y2 - y1)
    return {'slope': slope, 'intercept': x1 - slope * y1}


def at(line, y):
    return line['slope'] * y + line['intercept']


def calibrate_frame(left, right, lane_width_m, image=(IMAGE_HEIGHT, IMAGE_WIDTH)):
    height_px, width_px = image
    values = [lane_width_m, height_px, width_px, left['slope'], left['intercept'], right['slope'], right['intercept']]
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values) or min(lane_width_m,height_px,width_px)<=0:
        raise ValueError('finite geometry and positive assumed dimensions required')
    ys = [0.62, 0.80]
    widths = [at(right, y) - at(left, y) for y in ys]
    if min(widths)<=0:
        raise ValueError('boundaries cross within measurement rows')
    mid = [(at(right, y) + at(left, y)) / 2 for y in ys]
    k = (widths[1] - widths[0]) / (ys[1] - ys[0])
    if k <= 1e-4:
        raise ValueError('width must grow toward the bottom of the image')
    horizon = ys[0] - widths[0] / k
    if not 0 < horizon < 1:
        raise ValueError('implausible horizon')
    slope_mid = (mid[1] - mid[0]) / (ys[1] - ys[0])
    intercept_mid = mid[0] - slope_mid * ys[0]
    camera_height = lane_width_m * height_px / (k * width_px)
    camera_offset = -slope_mid * camera_height * width_px / height_px
    principal_x = intercept_mid + slope_mid * horizon
    return {'k': round(k, 4), 'horizon': round(horizon, 4),
            'cameraHeightM': round(camera_height, 3),
            'cameraOffsetM': round(camera_offset, 3),
            'vanishingPointX': round(principal_x, 4),
            'principalX': None,
            'metricValidated': False,
            'metricStatus': 'simplified_model_estimate_only',
            'assumedLaneWidthM': lane_width_m,
            'slopeMid': round(slope_mid, 5)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--lane-width', type=float, default=3.5)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    truth = json.loads((args.dataset / 'corridor-v2' / 'lane-check.json').read_text(encoding='utf-8'))['frames']
    frames, rows = [], []
    for sample, record in truth.items():
        if record.get('laneChange'):
            continue
        left, right = record.get('left') or {}, record.get('right') or {}
        if left.get('verdict') != 'drawn' or right.get('verdict') != 'drawn':
            continue
        result = calibrate_frame(line_of(left['points']), line_of(right['points']), args.lane_width)
        rows.append(dict(sample=sample, **result))
        frames.append(sample)
    if not rows:
        raise SystemExit('no frames with both boundaries drawn')
    summary = {'laneWidthM': args.lane_width, 'frames': frames, 'perFrame': rows,
               'median': {key: round(statistics.median(r[key] for r in rows), 3)
                          for key in ('k', 'horizon', 'cameraHeightM', 'cameraOffsetM', 'vanishingPointX')},
               'note': ('two frames only; lens distortion and camera pitch ignored; hug-the-line '
                        'recording should validate cameraOffsetM and the assumed lane width')}
    summary['metricValidated'] = False
    summary['note'] = 'Line intersection is a road vanishing point, NOT camera principal point. Height/offset are legacy simplified-model estimates conditional on assumed lane width, pose and intrinsics; not validated metric calibration.'
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.output:
        args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
