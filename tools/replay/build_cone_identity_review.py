"""Freeze Coneslayer proposals and per-box inspection crops across recording dates."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from adas_api import decode
from experiment_cones import ConeDetector

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / 'tools/replay/models/coneslayer-experiment/coneslayer-simplified.onnx'
THRESHOLD = .5
CLASSES = ['cone', 'delineator', 'traffic_light', 'tail_light', 'reflection',
           'impact_cushion', 'vehicle_edge', 'other', 'uncertain']
RECORDINGS = [
    ('development', '20261103_073507', [
        (1725.060, 'bus_tail_lights'), (2186.24, 'work_zone'),
        (2192.64, 'work_zone'), (2199.04, 'work_zone'),
        (3150.014, 'vehicle_edges'),
    ]),
    # This observation shares the same intersection as the Nov 6 red-light frames.
    ('fixed_regression', '20261104_073801', [(442.5, 'overpass_red_reflections')]),
    ('cross_date_check', '20261104_073801', [
        (1942.5, 'road_maintenance'),
        (2842.5, 'toll_approach'), (2867, 'toll_cones'),
        (2872.5, 'toll_cones'), (2882, 'toll_after_cones'),
        (3052.5, 'hood_reflection'),
    ]),
]


def samples():
    for split, session, targets in RECORDINGS:
        folder = ROOT.parent / session
        for target, group in targets:
            rgb, pts = decode(folder, target)
            if abs(pts - target) > .08:
                raise ValueError(f'Frame unavailable near {session} {target}: {pts}')
            yield split, session, group, pts, rgb
    fixed = ROOT / 'reports/20261106_commute/fixed-samples'
    manifest = json.loads((fixed / 'labels.json').read_text(encoding='utf-8'))
    for sample in manifest['samples']:
        rgb = np.asarray(Image.open(fixed / (sample['id'] + '-raw.png')).convert('RGB'))
        if hashlib.sha256(rgb.tobytes()).hexdigest() != sample['rgbSha256']:
            raise ValueError(f'Frame hash changed: {sample["id"]}')
        yield 'fixed_regression', manifest['session'], sample['group'], sample['sourceSeconds'], rgb



def mined_samples(reports):
    for path in reports:
        report = json.loads(path.read_text(encoding='utf-8'))
        session = report['session']
        if path.stem != session or len(session) != 15 or not session.replace('_', '').isdigit():
            raise ValueError(f'Invalid mining session: {session}')
        if report['threshold'] != THRESHOLD:
            raise ValueError(f'Mining used a different threshold: {path}')
        for row in report['samples']:
            if row['count']:
                rgb, pts = decode(ROOT.parent / session, row['target'])
                if abs(pts - row['time']) > .002:
                    raise ValueError(f'Frame differs from mining snapshot: {path} at {pts}')
                yield 'additional_date_probe', session, 'mined_candidates', pts, rgb

def pixels(box, width, height):
    return tuple(round(v * axis) for v, axis in zip(box, (width, height, width, height)))


def draw_review(image, frame_id, group, candidates):
    frame = image.copy()
    draw = ImageDraw.Draw(frame)
    for row in candidates:
        x0, y0, x1, y1 = pixels(row['box'], *image.size)
        draw.rectangle((x0, y0, x1, y1), outline='yellow', width=2)
        draw.text((x0, max(0, y0 - 13)), row['id'], stroke_width=2, stroke_fill='black', fill='white')
    frame.thumbnail((640, 360))
    page = Image.new('RGB', (640, frame.height + 28 + 121 * ((len(candidates) + 3) // 4)), '#1a2634')
    page.paste(frame, (0, 28))
    draw = ImageDraw.Draw(page)
    draw.text((8, 8), f'{frame_id}    {group}', fill='white')
    for i, row in enumerate(candidates):
        x0, y0, x1, y1 = pixels(row['box'], *image.size)
        padding = max(12, round(max(x1 - x0, y1 - y0) * .5))
        left, top = max(0, x0 - padding), max(0, y0 - padding)
        crop = image.crop((left, top, min(image.width, x1 + padding), min(image.height, y1 + padding)))
        scale = min(150 / crop.width, 94 / crop.height)
        crop = crop.resize((round(crop.width * scale), round(crop.height * scale)))
        crop_draw = ImageDraw.Draw(crop)
        crop_draw.rectangle(tuple((value - offset) * scale for value, offset in
                                  zip((x0, y0, x1, y1), (left, top, left, top))),
                            outline='yellow', width=1)
        column, band = (i % 4) * 160, 28 + frame.height + (i // 4) * 121
        page.paste(crop, (column + 4, band + 21))
        draw.text((column + 4, band + 4), f'{row["id"]}   {row["score"]:.2f}', fill='white')
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--mining', type=Path, nargs='+', help='Freeze candidate-bearing frames from existing mining reports')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    detector = ConeDetector(MODEL)
    frames = []
    source = mined_samples(args.mining) if args.mining else samples()
    for index, (split, session, group, pts, rgb) in enumerate(source, 1):
        frame_id = f'f{index:02d}'
        raw = Image.fromarray(rgb)
        raw.save(args.output / f'{frame_id}.png')
        detections = sorted(detector.infer(rgb, THRESHOLD), key=lambda item: item['box'])
        candidates = [dict(id=f'{frame_id}-{i}', box=o['box'], score=o['score'])
                      for i, o in enumerate(detections, 1)]
        draw_review(raw, frame_id, group, candidates).save(args.output / f'{frame_id}-review.jpg', quality=92)
        frames.append(dict(id=frame_id, split=split, session=session, group=group, videoPts=pts,
                           rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(), candidates=candidates))
        print(frame_id, split, group, f'{pts:.3f}', len(candidates), flush=True)
    manifest = dict(scope='Candidate identity review on selected frames. No exhaustive object annotation.',
                    threshold=THRESHOLD, modelSha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
                    classes=CLASSES, frames=frames)
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
