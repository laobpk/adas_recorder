"""Fast speed-limit scan: dense detection, online tracking, OCR only the clearest crops.

Detection is cheap (~2-4 ms/frame), OCR is not, so sampling runs at 0.1 s by default and
only the three largest appearances of each tracked sign are saved for OCR. This raises
the detection frequency without OCR cost growing with it.
"""
import argparse
import json
from pathlib import Path

import cv2

import hug_boundary as hb
import speed_signs as ss

OUT = hb.ROOT / 'reports/20261111_speed_signs'
KEEP = 3


def centre(box):
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--start', type=float, default=None)
    parser.add_argument('--end', type=float, default=None)
    parser.add_argument('--step', type=float, default=0.1)
    parser.add_argument('--keep', type=int, default=KEEP)
    args = parser.parse_args()
    folder = hb.ROOT.parent / args.session
    out = OUT / args.session
    crops = out / 'crops_fast'
    crops.mkdir(parents=True, exist_ok=True)
    for old in crops.glob('*.jpg'):
        old.unlink()
    tracks = []
    best_crops = {}
    frames = 0
    with ss.av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        if args.start:
            container.seek(int(max(0.0, args.start - 1.0) / float(stream.time_base)), stream=stream, backward=True)
        next_sample = args.start or 0.0
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if args.start and pts < args.start:
                continue
            if args.end and pts > args.end:
                break
            if pts < next_sample:
                continue
            next_sample += args.step
            frames += 1
            rgb = frame.to_ndarray(format='rgb24')
            for candidate in ss.candidates(rgb)[:2]:
                x1, y1, x2, y2 = candidate['box']
                width = x2 - x1
                if width < 14:
                    continue
                cx, cy = centre(candidate['box'])
                best, best_distance = None, None
                for track in tracks:
                    last = track[-1]
                    if pts - last['time'] > 0.8:
                        continue
                    distance = ((cx - last['cx']) ** 2 + (cy - last['cy']) ** 2) ** 0.5
                    if distance > max(60.0, 1.2 * width):
                        continue
                    if best_distance is None or distance < best_distance:
                        best, best_distance = track, distance
                hit = {'time': round(pts, 3), 'box': [x1, y1, x2, y2], 'cx': cx, 'cy': cy, 'width': width}
                if best is None:
                    best = [hit]
                    tracks.append(best)
                else:
                    best.append(hit)
                crop = rgb[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8].copy()
                if crop.size:
                    bucket = best_crops.setdefault(id(best), [])
                    bucket.append((width, hit['time'], hit['box'], crop))
                    bucket.sort(key=lambda item: item[0], reverse=True)
                    del bucket[args.keep:]
    selected = []
    for track in tracks:
        if len(track) < 2:
            continue
        selected.extend(sorted(best_crops.get(id(track), []), key=lambda item: item[1]))
    rows = []
    for width, time, box, crop in selected:
        x1, y1, x2, y2 = box
        crop = cv2.resize(crop, (crop.shape[1] * 4, crop.shape[0] * 4), interpolation=cv2.INTER_CUBIC)
        name = f'{len(rows):04d}-{time:.2f}.jpg'
        cv2.imwrite(str(crops / name), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR), [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        rows.append({'time': time, 'box': box, 'width': width, 'crop': name})
    (out / 'fast_candidates.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'frames': frames, 'tracks': len(tracks), 'cropped': len(rows)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
