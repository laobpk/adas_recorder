"""Yellow-line detector for the left hug boundary.

The lane-row log does not cover the yellow edge line, so calibrating the left side
needs image evidence. This detects yellow pixels in a lower-left ROI, fits a line with
RANSAC, and reports the drift from the default left boundary.
"""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261111_yellow_line'
ROI = (0.12, 0.58, 0.55, 0.90)  # x1, y1, x2, y2 in normalized coordinates
HUE_RANGE = (15, 40)
MIN_SATURATION = 90
MIN_VALUE = 70
BAND_PX = 4
MIN_BAND_PIXELS = 3
INLIER_TOL = 0.012
DEFAULT = hb.line_from(hb.LEFT_POINTS)


def yellow_points(rgb):
    height, width = rgb.shape[:2]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue, saturation, value = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = ((hue >= HUE_RANGE[0]) & (hue <= HUE_RANGE[1])
            & (saturation >= MIN_SATURATION) & (value >= MIN_VALUE)).astype(np.uint8)
    x1, y1, x2, y2 = (int(ROI[0] * width), int(ROI[1] * height), int(ROI[2] * width), int(ROI[3] * height))
    points = []
    for top in range(y1, y2, BAND_PX):
        band = mask[top:top + BAND_PX, x1:x2]
        ys, xs = np.nonzero(band)
        if len(xs) < MIN_BAND_PIXELS:
            continue
        if (xs.max() - xs.min()) > 0.04 * width:
            continue
        points.append(((top + BAND_PX / 2) / height, float(np.median(xs) + x1) / width))
    return points, mask


def ransac(points, iterations=300, seed=0):
    if len(points) < 2:
        return None
    rng = np.random.default_rng(seed)
    array = np.array(points)
    best = None
    for _ in range(iterations):
        i, j = rng.choice(len(array), 2, replace=False)
        if abs(array[j, 0] - array[i, 0]) < 1e-6:
            continue
        slope = (array[j, 1] - array[i, 1]) / (array[j, 0] - array[i, 0])
        intercept = array[i, 1] - slope * array[i, 0]
        inliers = np.abs(array[:, 1] - (slope * array[:, 0] + intercept)) < INLIER_TOL
        if best is None or inliers.sum() > best[0]:
            best = (int(inliers.sum()), float(slope), float(intercept), inliers)
    if best is None or best[0] < 3:
        return None
    inliers = best[3]
    slope, intercept = np.polyfit(array[inliers, 0], array[inliers, 1], 1)
    residual = float(np.abs(array[inliers, 1] - (slope * array[inliers, 0] + intercept)).max())
    return {'slope': float(slope), 'intercept': float(intercept), 'inliers': int(inliers.sum()), 'residual': residual}


def drift_px(line, prior=DEFAULT):
    return round(sum(abs((line['slope'] - prior['slope']) * y + (line['intercept'] - prior['intercept']))
                     for y in hb.ROWS) / len(hb.ROWS) * 1280, 1)


def detect(rgb):
    points, _ = yellow_points(rgb)
    fit = ransac(points)
    if fit is None:
        return {'fit': None, 'points': len(points)}
    fit['driftPx'] = drift_px(fit)
    return {'fit': fit, 'points': len(points)}


def frame_at(session, time):
    with av.open(str(session / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if abs(pts - time) < delta:
                best, delta = frame, abs(pts - time)
            if pts > time + 0.07:
                break
        return best.to_ndarray(format='rgb24') if best is not None else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default=str(hb.SESSION))
    parser.add_argument('--times', type=float, nargs='+', default=[209.577, 205.4, 211.6, 1000.0, 3341.2])
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    session = Path(args.session)
    results = []
    for time in args.times:
        rgb = frame_at(session, time)
        if rgb is None:
            continue
        result = detect(rgb)
        results.append({'time': time, **result})
        print(json.dumps({'time': time, 'fit': result['fit'], 'points': result['points']}, ensure_ascii=False))
        if args.save:
            image = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            height, width = image.shape[:2]
            _, mask = yellow_points(rgb)
            ys, xs = np.nonzero(mask)
            for x, y in zip(xs[::1], ys[::1]):
                image[y, x] = (0, 255, 255)
            fit = result['fit']
            if fit:
                for y in np.arange(ROI[1], ROI[3], 0.01):
                    px = int((fit['slope'] * y + fit['intercept']) * width)
                    py = int(y * height)
                    cv2.circle(image, (px, py), 3, (0, 255, 0), -1)
            cv2.imwrite(str(OUT / f'frame-{time:.1f}.png'), image)
    (OUT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
