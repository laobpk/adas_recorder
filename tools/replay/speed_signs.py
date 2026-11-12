"""Detect Chinese speed-limit sign candidates (white disc, red ring, black digits).

Contour-based on the red mask rather than Hough circles: highway signs are small and
the full-frame Hough search produced hundreds of false circles.
"""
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
    mask = cv2.bitwise_or(cv2.inRange(hsv, (0, 40, 40), (14, 255, 255)),
                          cv2.inRange(hsv, (166, 40, 40), (180, 255, 255)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))


def candidates(rgb, min_size=14, max_size=180):
    mask = red_mask(rgb)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if not (min_size <= w <= max_size and min_size <= h <= max_size):
            continue
        if not 0.62 <= w / h <= 1.62:
            continue
        if w * h < 200:
            continue
        box_mask = mask[y:y + h, x:x + w]
        red_fraction = float((box_mask > 0).mean())
        if red_fraction < 0.12:
            continue
        inner = gray[y + h // 4:y + 3 * h // 4, x + w // 4:x + 3 * w // 4]
        if inner.size == 0:
            continue
        brightness = float(inner.mean()) / 255
        inner_red = float((mask[y + h // 3:y + 2 * h // 3, x + w // 3:x + 2 * w // 3] > 0).mean())
        if brightness < 0.35 or inner_red > 0.25:
            continue
        score = round(min(1.0, red_fraction * 0.7 + brightness * 0.5), 3)
        found.append({'box': [int(x), int(y), int(x + w), int(y + h)], 'score': score,
                      'redFraction': round(red_fraction, 3), 'brightness': round(brightness, 3)})
    found.sort(key=lambda item: item['score'], reverse=True)
    return found


def frame_at(folder, time):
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
        return None if best is None else best.to_ndarray(format='rgb24')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--time', type=float, default=1097.9)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    folder = hb.ROOT.parent / args.session
    rgb = frame_at(folder, args.time)
    found = candidates(rgb)
    print(json.dumps({'time': args.time, 'candidates': found[:8]}, ensure_ascii=False))
    if args.save:
        out = OUT / args.session
        out.mkdir(parents=True, exist_ok=True)
        image = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        for index, item in enumerate(found[:12], 1):
            x1, y1, x2, y2 = item['box']
            cv2.rectangle(image, (x1, y1), (x2, y2), (0, 255, 0), 2)
            crop = rgb[max(0, y1 - 6):y2 + 6, max(0, x1 - 6):x2 + 6]
            if crop.size:
                crop = cv2.resize(crop, (crop.shape[1] * 4, crop.shape[0] * 4), interpolation=cv2.INTER_LANCZOS4)
                cv2.imwrite(str(out / f'cand-{args.time:.0f}-{index}.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
        cv2.imwrite(str(out / f'frame-{args.time:.0f}.png'), image)


if __name__ == '__main__':
    main()
