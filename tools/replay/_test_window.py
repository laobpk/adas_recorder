import json
import subprocess
import sys
from pathlib import Path

import cv2

import hug_boundary as hb
import speed_signs as ss

folder = hb.ROOT.parent / '20261106_073531'
out = hb.ROOT / 'reports/20261111_speed_signs/window'
out.mkdir(parents=True, exist_ok=True)
for old in out.glob('*.png'):
    old.unlink()
rows = []
for i in range(0, 25):
    time = 1090 + i * 0.5
    rgb = ss.frame_at(folder, time)
    if rgb is None:
        continue
    for index, candidate in enumerate(ss.candidates(rgb)[:3]):
        x1, y1, x2, y2 = candidate['box']
        crop = rgb[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8]
        if crop.size == 0:
            continue
        crop = cv2.resize(crop, (crop.shape[1] * 8, crop.shape[0] * 8), interpolation=cv2.INTER_LANCZOS4)
        name = f'{time:.1f}-{index}.png'
        cv2.imwrite(str(out / name), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
        rows.append({'time': time, 'box': candidate['box'], 'crop': name, 'score': candidate['score']})
result = out / 'ocr.json'
subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                str(hb.ROOT / 'tools/replay/ocr_batch.ps1'), '-Dir', str(out), '-OutFile', str(result)],
               check=True, stdout=subprocess.DEVNULL)
ocr = {item['file']: item['text'] for item in json.loads(result.read_text(encoding='utf-8-sig'))}
for row in rows:
    text = ocr.get(row['crop'], '').strip()
    print(round(row['time'], 1), row['score'], text, row['box'], row['crop'])
