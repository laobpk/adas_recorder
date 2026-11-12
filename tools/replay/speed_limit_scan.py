"""Scan a session for speed-limit signs: red-ring candidates + Windows OCR digits.

The OCR uses the local Windows.Media.Ocr engine (en-US handles digits well); candidates
come from the red-ring contour detector. Results include the sign box, OCR text and the
parsed km/h value so precision can be checked by eye.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import cv2

import hug_boundary as hb
import speed_signs as ss

OUT = hb.ROOT / 'reports/20261111_speed_signs'
OCR_SCRIPT = hb.ROOT / 'tools/replay/ocr_batch.ps1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--step', type=float, default=2.0)
    parser.add_argument('--dedupe', type=float, default=12.0)
    parser.add_argument('--crops-only', action='store_true', help='only detect and save crops')
    parser.add_argument('--assemble', action='store_true', help='parse an existing ocr.json into detections')
    args = parser.parse_args()
    folder = hb.ROOT.parent / args.session
    out = OUT / args.session
    crops = out / 'crops'
    if args.assemble:
        rows = json.loads((out / 'candidates.json').read_text(encoding='utf-8'))
        ocr = {item['file']: item['text'] for item in json.loads((out / 'ocr.json').read_text(encoding='utf-8-sig'))}
        detections = []
        for row in rows:
            text = ocr.get(row['crop'], '')
            numbers = re.findall(r'\d{2,3}', text.replace(' ', ''))
            value = int(numbers[0]) if numbers and 5 <= int(numbers[0]) <= 200 else None
            detections.append(dict(row, ocr=text, value=value))
        (out / 'detections.json').write_text(json.dumps(detections, ensure_ascii=False, indent=2), encoding='utf-8')
        valid = [item for item in detections if item['value']]
        print(json.dumps({'session': args.session, 'candidates': len(rows), 'ocrValues': len(valid)}, ensure_ascii=False))
        for item in valid[:20]:
            print(item['time'], item['value'], repr(item['ocr']), item['box'])
        return
    crops.mkdir(parents=True, exist_ok=True)
    for old in crops.glob('*.png'):
        old.unlink()

    rows = []
    with ss.av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        next_sample = 0.0
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < next_sample:
                continue
            next_sample += args.step
            rgb = frame.to_ndarray(format='rgb24')
            for index, candidate in enumerate(ss.candidates(rgb)[:2]):
                if any(abs(pts - other['time']) < args.dedupe for other in rows):
                    continue
                x1, y1, x2, y2 = candidate['box']
                pad = 8
                crop = rgb[max(0, y1 - pad):y2 + pad, max(0, x1 - pad):x2 + pad]
                if crop.size == 0:
                    continue
                crop = cv2.resize(crop, (crop.shape[1] * 8, crop.shape[0] * 8), interpolation=cv2.INTER_LANCZOS4)
                name = f'{len(rows):03d}-{pts:.1f}-{index}.png'
                cv2.imwrite(str(crops / name), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
                rows.append({'time': round(pts, 3), 'box': [x1, y1, x2, y2], 'score': candidate['score'], 'crop': name})
    (out / 'candidates.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.crops_only:
        print(json.dumps({'session': args.session, 'candidates': len(rows), 'crops': str(crops)}, ensure_ascii=False))
        return

    result_file = out / 'ocr.json'
    subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(OCR_SCRIPT),
                    '-Dir', str(crops), '-OutFile', str(result_file)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ocr = {item['file']: item['text'] for item in json.loads(result_file.read_text(encoding='utf-8-sig'))}
    detections = []
    for row in rows:
        text = ocr.get(row['crop'], '')
        numbers = re.findall(r'\d{2,3}', text.replace(' ', ''))
        value = int(numbers[0]) if numbers and 5 <= int(numbers[0]) <= 200 else None
        detections.append(dict(row, ocr=text, value=value))
    (out / 'detections.json').write_text(json.dumps(detections, ensure_ascii=False, indent=2), encoding='utf-8')
    valid = [item for item in detections if item['value']]
    print(json.dumps({'session': args.session, 'candidates': len(rows), 'ocrValues': len(valid)}, ensure_ascii=False))
    for item in valid[:12]:
        print(item['time'], item['value'], item['ocr'], item['box'])


if __name__ == '__main__':
    main()
