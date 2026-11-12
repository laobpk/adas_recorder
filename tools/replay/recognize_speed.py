"""Prototype digit reading for a detected speed-limit sign (template matching).

The sign is a white disc with a red ring and black digits. This crops the disc, finds
dark digit components inside it, and matches each against rendered 0-9 templates.
"""
import argparse
import json

import cv2
import numpy as np

import hug_boundary as hb
import speed_signs as ss

TEMPLATE_SIZE = (20, 28)


def templates():
    result = {}
    for digit in '0123456789':
        canvas = np.zeros((32, 32), np.uint8)
        cv2.putText(canvas, digit, (4, 28), cv2.FONT_HERSHEY_DUPLEX, 1.1, 255, 2, cv2.LINE_AA)
        ys, xs = np.nonzero(canvas)
        if len(xs) == 0:
            continue
        canvas = canvas[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        result[digit] = cv2.resize(canvas, TEMPLATE_SIZE, interpolation=cv2.INTER_AREA)
    return result


def read_sign(rgb, box):
    x1, y1, x2, y2 = box
    crop = rgb[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    head = templates()
    height, width = crop.shape[:2]
    inner = crop[int(height * 0.20):int(height * 0.80), int(width * 0.20):int(width * 0.80)]
    if inner.size == 0:
        return None
    gray = cv2.cvtColor(inner, cv2.COLOR_RGB2GRAY)
    scale = 6
    gray = cv2.resize(gray, (gray.shape[1] * scale, gray.shape[0] * scale), interpolation=cv2.INTER_LANCZOS4)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    height, width = binary.shape
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    digits = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if h < 0.20 * height or h > 0.92 * height:
            continue
        if w < 4 or w > 0.62 * h:
            continue
        if cv2.contourArea(contour) < 40:
            continue
        digits.append((x, y, w, h, contour))
    digits.sort(key=lambda item: item[0])
    readings = []
    for x, y, w, h, contour in digits[:4]:
        patch = binary[y:y + h, x:x + w]
        patch = cv2.resize(patch, TEMPLATE_SIZE, interpolation=cv2.INTER_AREA)
        best, score = None, -1
        for digit, template in head.items():
            value = float(cv2.matchTemplate(patch, template, cv2.TM_CCOEFF_NORMED)[0, 0])
            if value > score:
                best, score = digit, value
        readings.append({'digit': best, 'score': round(score, 3), 'box': [x // scale, y // scale, w // scale, h // scale]})
    text = ''.join(item['digit'] for item in readings)
    return {'text': text, 'digits': readings, 'components': len(digits)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--time', type=float, default=1097.9)
    parser.add_argument('--box', type=int, nargs=4, default=None)
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    folder = hb.ROOT.parent / args.session
    rgb = ss.frame_at(folder, args.time)
    box = args.box or (ss.candidates(rgb)[0]['box'] if ss.candidates(rgb) else None)
    if box is None:
        raise SystemExit('no candidate at this time')
    result = read_sign(rgb, box)
    print(json.dumps({'time': args.time, 'box': box, **result}, ensure_ascii=False))
    if args.save:
        out = hb.ROOT / 'reports/20261111_speed_signs' / args.session
        out.mkdir(parents=True, exist_ok=True)
        x1, y1, x2, y2 = box
        crop = rgb[y1:y2, x1:x2]
        crop = cv2.resize(crop, (crop.shape[1] * 6, crop.shape[0] * 6), interpolation=cv2.INTER_LANCZOS4)
        cv2.imwrite(str(out / f'read-{args.time:.0f}.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))


if __name__ == '__main__':
    main()
