"""Compare the manual click, the snap-to-line-centre correction and the default boundary.

Renders one frame with three lines and the detected lane runs, and reports the drift
and painted-line width at the two click rows.
"""
import argparse
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw
import numpy as np

import hug_boundary as hb
import session_calibration as sc

OUT = hb.ROOT / 'reports/20261111_calibration_compare'


def line_from(points):
    (x1, y1), (x2, y2) = points
    slope = (x2 - x1) / (y2 - y1)
    return {'slope': slope, 'intercept': x1 - slope * y1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--time', type=float, default=341.0)
    parser.add_argument('--side', default='right')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    root = hb.ROOT.parent
    folder = root / args.session

    current = json.loads((hb.ROOT / 'calibration/sessions' / f'{args.session}.json').read_text(encoding='utf-8'))
    side_data = current[args.side]
    clicked = side_data.get('clickedPoints') or side_data['points']
    rows = sc._lane_rows(root, args.session, args.time)
    snapped, snap_info = sc._snap([list(p) for p in clicked], rows)
    clicked_line = line_from(clicked)
    snapped_line = line_from(snapped)
    default_line = sc.DEFAULT[args.side]
    result = {
        'session': args.session, 'time': args.time, 'side': args.side,
        'clicked': clicked, 'snapped': snapped, 'snapInfo': snap_info,
        'clickedLine': clicked_line, 'snappedLine': snapped_line,
        'driftClickedPx': sc._drift(clicked_line, default_line),
        'driftSnappedPx': sc._drift(snapped_line, default_line),
        'snapShiftPx': [round((s[0] - c[0]) * 1280, 1) for s, c in zip(snapped, clicked)],
    }

    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, args.time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
        best, delta = None, 1e9
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if abs(pts - args.time) < delta:
                best, delta = frame, abs(pts - args.time)
            if pts > args.time + 0.07:
                break
        image = Image.fromarray(best.to_ndarray(format='rgb24'))
    drawer = ImageDraw.Draw(image)
    for y in np.arange(0.55, 0.86, 0.01):
        drawer.ellipse([hb.at(default_line, y) * 1280 - 2, y * 720 - 2, hb.at(default_line, y) * 1280 + 2, y * 720 + 2], fill=(0, 255, 0))
        drawer.ellipse([hb.at(clicked_line, y) * 1280 - 2, y * 720 - 2, hb.at(clicked_line, y) * 1280 + 2, y * 720 + 2], fill=(255, 0, 0))
        drawer.ellipse([hb.at(snapped_line, y) * 1280 - 2, y * 720 - 2, hb.at(snapped_line, y) * 1280 + 2, y * 720 + 2], fill=(255, 220, 0))
    for row in rows:
        for x1, x2 in row['runs']:
            drawer.rectangle([x1 * 1280, row['y'] * 720 - 1, x2 * 1280, row['y'] * 720 + 1], outline=(255, 255, 255))
            drawer.text(((x1 + x2) / 2 * 1280, row['y'] * 720 - 12), f'{(x2 - x1) * 1280:.0f}px', fill=(255, 255, 255))
    for point, color in ((clicked, (255, 60, 60)), (snapped, (255, 220, 0))):
        for x, y in point:
            drawer.ellipse([x * 1280 - 6, y * 720 - 6, x * 1280 + 6, y * 720 + 6], outline=color, width=2)
    name = f'{args.side}-{args.time:.0f}.png'
    image.save(OUT / name)
    result['image'] = name
    (OUT / f'{args.side}-{args.time:.0f}.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('clicked', 'snapped', 'snapInfo', 'driftClickedPx', 'driftSnappedPx', 'snapShiftPx')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
