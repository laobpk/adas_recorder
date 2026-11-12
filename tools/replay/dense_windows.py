"""Dense re-scan (0.25 s) around coarse sign events to give each sign more votes."""
import argparse
import json

import cv2

import hug_boundary as hb
import speed_signs as ss

OUT = hb.ROOT / 'reports/20261111_speed_signs'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--span', type=float, default=1.5)
    parser.add_argument('--step', type=float, default=0.25)
    args = parser.parse_args()
    out = OUT / args.session
    tracks = json.loads((out / 'tracks.json').read_text(encoding='utf-8'))
    crops = out / 'crops_dense'
    crops.mkdir(parents=True, exist_ok=True)
    for old in crops.glob('*.png'):
        old.unlink()
    folder = hb.ROOT.parent / args.session
    rows = []
    windows = sorted({(round(event['start'] - args.span, 3), round(event['end'] + args.span, 3)) for event in tracks})
    for start, end in windows:
        time = start
        while time <= end:
            rgb = ss.frame_at(folder, time)
            if rgb is not None:
                for index, candidate in enumerate(ss.candidates(rgb)[:2]):
                    x1, y1, x2, y2 = candidate['box']
                    crop = rgb[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8]
                    if crop.size == 0:
                        continue
                    crop = cv2.resize(crop, (crop.shape[1] * 8, crop.shape[0] * 8), interpolation=cv2.INTER_LANCZOS4)
                    name = f'{len(rows):04d}-{time:.2f}-{index}.png'
                    cv2.imwrite(str(crops / name), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
                    rows.append({'time': round(time, 3), 'box': [x1, y1, x2, y2],
                                 'score': candidate['score'], 'crop': name})
            time = round(time + args.step, 3)
    (out / 'dense_candidates.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'windows': len(windows), 'candidates': len(rows)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
