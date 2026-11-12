"""Scan a session for round red-ring candidates that could be Chinese speed-limit signs."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261111_speed_signs'


def red_mask(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lower1 = cv2.inRange(hsv, (0, 90, 60), (12, 255, 255))
    lower2 = cv2.inRange(hsv, (168, 90, 60), (180, 255, 255))
    mask = cv2.bitwise_or(lower1, lower2)
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))


def score_circle(mask, gray, cx, cy, radius):
    height, width = mask.shape
    size = radius * 2 + 4
    x1, y1 = max(0, cx - size), max(0, cy - size)
    x2, y2 = min(width, cx + size), min(height, cy + size)
    if x2 - x1 < 16 or y2 - y1 < 16:
        return None
    local = mask[y1:y2, x1:x2]
    yy, xx = np.mgrid[0:local.shape[0], 0:local.shape[1]]
    distance = np.sqrt((xx - (cx - x1)) ** 2 + (yy - (cy - y1)) ** 2)
    ring = (distance > radius * 0.72) & (distance < radius * 1.12)
    inner = distance < radius * 0.62
    if ring.sum() < 20 or inner.sum() < 20:
        return None
    ring_red = local[ring].mean() / 255
    grey_crop = gray[y1:y2, x1:x2]
    inner_bright = grey_crop[inner].mean() / 255
    if ring_red < 0.45 or inner_bright < 0.55:
        return None
    return round(float(ring_red * 0.6 + inner_bright * 0.4), 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--step', type=float, default=1.0)
    parser.add_argument('--limit', type=int, default=40)
    parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args()
    folder = hb.ROOT.parent / args.session
    out = args.out / args.session
    out.mkdir(parents=True, exist_ok=True)
    candidates = []
    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        next_sample = 0.0
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < next_sample:
                continue
            next_sample += args.step
            rgb = frame.to_ndarray(format='rgb24')
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            mask = red_mask(rgb)
            circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, dp=1.2, minDist=24,
                                       param1=90, param2=26, minRadius=7, maxRadius=42)
            if circles is None:
                continue
            for cx, cy, radius in np.round(circles[0]).astype(int)[:6]:
                score = score_circle(mask, gray, cx, cy, radius)
                if score is None:
                    continue
                candidates.append({'time': round(pts, 3), 'score': score,
                                   'box': [int(cx - radius), int(cy - radius), int(cx + radius), int(cy + radius)]})
    candidates.sort(key=lambda item: item['score'], reverse=True)
    kept = []
    for candidate in candidates:
        if any(abs(candidate['time'] - other['time']) < 20 for other in kept):
            continue
        kept.append(candidate)
        if len(kept) >= args.limit:
            break
    (out / 'candidates.json').write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding='utf-8')

    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, candidate in enumerate(kept, 1):
            container.seek(int(max(0.0, candidate['time'] - 0.1) / float(stream.time_base)), stream=stream, backward=True)
            best, delta = None, 1e9
            for frame in container.decode(stream):
                pts = float(frame.pts * stream.time_base)
                if abs(pts - candidate['time']) < delta:
                    best, delta = frame, abs(pts - candidate['time'])
                if pts > candidate['time'] + 0.07:
                    break
            rgb = best.to_ndarray(format='rgb24')
            x1, y1, x2, y2 = candidate['box']
            pad = 8
            crop = rgb[max(0, y1 - pad):y2 + pad, max(0, x1 - pad):x2 + pad]
            if crop.size == 0:
                continue
            crop = cv2.resize(crop, (crop.shape[1] * 4, crop.shape[0] * 4), interpolation=cv2.INTER_LANCZOS4)
            cv2.imwrite(str(out / f'{index:02d}-{candidate["time"]:.1f}.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
    print(json.dumps({'session': args.session, 'candidates': len(candidates), 'kept': len(kept)}, ensure_ascii=False))
    for candidate in kept[:10]:
        print(candidate)


if __name__ == '__main__':
    main()
