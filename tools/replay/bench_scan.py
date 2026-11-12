"""Benchmark the speed-limit scan at different sampling steps over a short window."""
import argparse
import json
import subprocess
import time
from pathlib import Path

import cv2

import hug_boundary as hb
import speed_signs as ss

OUT = hb.ROOT / 'reports/20261112_bench'


def run(session, start, end, step):
    folder = hb.ROOT.parent / session
    out = OUT / f'{start:.0f}-{end:.0f}-{step}'
    crops = out / 'crops'
    crops.mkdir(parents=True, exist_ok=True)
    for old in crops.glob('*.png'):
        old.unlink()
    started = time.perf_counter()
    rows = []
    with ss.av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, start - 1.0) / float(stream.time_base)), stream=stream, backward=True)
        next_sample = start
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < start:
                continue
            if pts > end:
                break
            if pts < next_sample:
                continue
            next_sample += step
            rgb = frame.to_ndarray(format='rgb24')
            for index, candidate in enumerate(ss.candidates(rgb)[:2]):
                x1, y1, x2, y2 = candidate['box']
                crop = rgb[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8]
                if crop.size == 0:
                    continue
                crop = cv2.resize(crop, (crop.shape[1] * 8, crop.shape[0] * 8), interpolation=cv2.INTER_LANCZOS4)
                cv2.imwrite(str(crops / f'{len(rows):04d}-{pts:.2f}-{index}.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
                rows.append({'time': round(pts, 2), 'box': [x1, y1, x2, y2], 'crop': f'{len(rows):04d}-{pts:.2f}-{index}.png'})
    scan_seconds = time.perf_counter() - started
    ocr_started = time.perf_counter()
    result = out / 'ocr.json'
    subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                    str(hb.ROOT / 'tools/replay/ocr_batch.ps1'), '-Dir', str(crops), '-OutFile', str(result)],
                   check=True, stdout=subprocess.DEVNULL)
    ocr_seconds = time.perf_counter() - ocr_started
    ocr = {item['file']: item['text'] for item in json.loads(result.read_text(encoding='utf-8-sig'))}
    values = [ocr.get(row['crop'], '').strip() for row in rows]
    numbers = sum(1 for text in values if any(ch.isdigit() for ch in text))
    return {'step': step, 'candidates': len(rows), 'scanS': round(scan_seconds, 1),
            'ocrS': round(ocr_seconds, 1), 'totalS': round(scan_seconds + ocr_seconds, 1),
            'withNumbers': numbers, 'crops': str(crops)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--start', type=float, default=980.0)
    parser.add_argument('--end', type=float, default=1000.0)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for step in (0.5, 0.25, 0.1):
        results.append(run(args.session, args.start, args.end, step))
        print(json.dumps(results[-1], ensure_ascii=False))
    (OUT / 'bench.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
