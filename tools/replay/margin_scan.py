import argparse
import json
import subprocess
from pathlib import Path

import cv2

import hug_boundary as hb
import speed_signs as ss

parser = argparse.ArgumentParser()
parser.add_argument('--time', type=float, default=2080)
parser.add_argument('--span', type=float, default=4)
parser.add_argument('--step', type=float, default=0.1)
parser.add_argument('--session', default='20261106_073531')
args = parser.parse_args()
folder = hb.ROOT.parent / args.session
out = hb.ROOT / 'reports/20261111_speed_signs' / f'margin-{args.time:.0f}'
out.mkdir(parents=True, exist_ok=True)
for old in out.glob('*.png'):
    old.unlink()
rows = []
count = int(args.span * 2 / args.step)
for i in range(count + 1):
    time = args.time - args.span + i * args.step
    rgb = ss.frame_at(folder, time)
    if rgb is None:
        continue
    candidates = ss.candidates(rgb)
    if not candidates:
        continue
    x1, y1, x2, y2 = candidates[0]['box']
    crop = rgb[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8]
    if crop.size == 0:
        continue
    crop = cv2.resize(crop, (crop.shape[1] * 8, crop.shape[0] * 8), interpolation=cv2.INTER_LANCZOS4)
    name = f'{time:.2f}.png'
    cv2.imwrite(str(out / name), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
    rows.append({'time': round(time, 2), 'size': [x2 - x1, y2 - y1], 'crop': name})
(out / 'rows.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'time': args.time, 'detected': len(rows), 'dir': str(out)}, ensure_ascii=False))
