import json
import subprocess
from pathlib import Path

import cv2

import hug_boundary as hb
import speed_signs as ss

folder = hb.ROOT.parent / '20261106_073531'
out = hb.ROOT / 'reports/20261111_speed_signs/margin'
out.mkdir(parents=True, exist_ok=True)
for old in out.glob('*.png'):
    old.unlink()
rows = []
for i in range(0, 36):
    time = 1096.5 + i * 0.1
    rgb = ss.frame_at(folder, time)
    if rgb is None:
        continue
    candidates = ss.candidates(rgb)
    if not candidates:
        rows.append({'time': round(time, 2), 'box': None, 'crop': None})
        continue
    x1, y1, x2, y2 = candidates[0]['box']
    crop = rgb[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8]
    if crop.size == 0:
        continue
    crop = cv2.resize(crop, (crop.shape[1] * 8, crop.shape[0] * 8), interpolation=cv2.INTER_LANCZOS4)
    name = f'{time:.2f}.png'
    cv2.imwrite(str(out / name), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
    rows.append({'time': round(time, 2), 'box': candidates[0]['box'], 'size': [x2 - x1, y2 - y1], 'crop': name})
result = out / 'ocr.json'
subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                str(hb.ROOT / 'tools/replay/ocr_batch.ps1'), '-Dir', str(out), '-OutFile', str(result)],
               check=True, stdout=subprocess.DEVNULL)
ocr = {item['file']: item['text'] for item in json.loads(result.read_text(encoding='utf-8-sig'))}
for row in rows:
    row['ocr'] = ocr.get(row['crop'], '').strip() if row['crop'] else ''
(out / 'margin.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
hit = [row for row in rows if row.get('ocr') == '120']
print(json.dumps({'samples': len(rows), 'detected': sum(1 for row in rows if row.get('box')),
                  'ocr120': len(hit),
                  'minSize': min((row['size'][0] for row in hit), default=None),
                  'maxSize': max((row['size'][0] for row in hit), default=None)}, ensure_ascii=False))
for row in rows:
    print(row['time'], row.get('size'), repr(row.get('ocr')))
