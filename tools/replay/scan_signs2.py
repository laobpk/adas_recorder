import argparse
import json
from pathlib import Path

import av
import cv2

import hug_boundary as hb
import speed_signs as ss

parser = argparse.ArgumentParser()
parser.add_argument('--session', default='20261106_073531')
parser.add_argument('--step', type=float, default=2.0)
parser.add_argument('--limit', type=int, default=30)
args = parser.parse_args()
folder = hb.ROOT.parent / args.session
out = hb.ROOT / 'reports/20261111_speed_signs' / args.session
out.mkdir(parents=True, exist_ok=True)
rows = []
with av.open(str(folder / 'camera.mp4')) as container:
    stream = container.streams.video[0]
    next_sample = 0.0
    for frame in container.decode(stream):
        pts = float(frame.pts * stream.time_base)
        if pts < next_sample:
            continue
        next_sample += args.step
        rgb = frame.to_ndarray(format='rgb24')
        for candidate in ss.candidates(rgb)[:2]:
            rows.append(dict(candidate, time=round(pts, 3)))
rows.sort(key=lambda item: item['score'], reverse=True)
kept = []
for row in rows:
    if any(abs(row['time'] - other['time']) < 15 for other in kept):
        continue
    kept.append(row)
    if len(kept) >= args.limit:
        break
(out / 'candidates.json').write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding='utf-8')
with av.open(str(folder / 'camera.mp4')) as container:
    stream = container.streams.video[0]
    for index, row in enumerate(kept, 1):
        container.seek(int(max(0.0, row['time'] - 0.1) / float(stream.time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if abs(pts - row['time']) < delta:
                best, delta = frame, abs(pts - row['time'])
            if pts > row['time'] + 0.07:
                break
        rgb = best.to_ndarray(format='rgb24')
        x1, y1, x2, y2 = row['box']
        pad = 10
        crop = rgb[max(0, y1 - pad):y2 + pad, max(0, x1 - pad):x2 + pad]
        if crop.size:
            crop = cv2.resize(crop, (crop.shape[1] * 5, crop.shape[0] * 5), interpolation=cv2.INTER_LANCZOS4)
            cv2.imwrite(str(out / f'{index:02d}-{row["time"]:.1f}.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
print(json.dumps({'session': args.session, 'raw': len(rows), 'kept': len(kept)}, ensure_ascii=False))
for row in kept[:15]:
    print(row['time'], row['score'], row['box'])
