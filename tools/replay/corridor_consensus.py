"""Corridor v2: require 3-of-5 temporal agreement before accepting a corridor.

v1 fits each frame independently: 80% of frames get a corridor, but only 9 of 30 stay
within 0.02 across +-0.13 s, so the lead would flicker. v2 keeps the same per-frame
fit and accepts a sample only when at least three of the five fits agree; the accepted
corridor is the mean of the agreeing fits.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from corridor_stability import corridor_of, frames_around
from perception import Engine

WIDTH_ROW = 0.65
MAX_SPREAD = 0.03
MIN_AGREE = 3


def consensus(corridors):
    usable = [c for c in corridors if c]
    if len(usable) < MIN_AGREE:
        return None
    lefts = [c['left']['slope'] * WIDTH_ROW + c['left']['intercept'] for c in usable]
    rights = [c['right']['slope'] * WIDTH_ROW + c['right']['intercept'] for c in usable]
    best = None
    for pick in range(len(usable)):
        group = [i for i in range(len(usable))
                 if abs(lefts[i] - lefts[pick]) <= MAX_SPREAD and abs(rights[i] - rights[pick]) <= MAX_SPREAD]
        if len(group) >= MIN_AGREE and (best is None or len(group) > len(best)):
            best = group
    if best is None:
        return None
    slopes_left = float(np.mean([usable[i]['left']['slope'] for i in best]))
    intercept_left = float(np.mean([usable[i]['left']['intercept'] for i in best]))
    slopes_right = float(np.mean([usable[i]['right']['slope'] for i in best]))
    intercept_right = float(np.mean([usable[i]['right']['intercept'] for i in best]))
    return {'left': {'slope': slopes_left, 'intercept': intercept_left},
            'right': {'slope': slopes_right, 'intercept': intercept_right},
            'support': len(best), 'validFits': len(usable)}


def relation(box, lines):
    left = lines['left']['slope'] * box[3] + lines['left']['intercept']
    right = lines['right']['slope'] * box[3] + lines['right']['intercept']
    centre = (box[0] + box[2]) / 2
    return 'inside' if left <= centre <= right else ('left' if centre < left else 'right')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    engine = Engine()

    summary = {'samples': 0, 'accepted': 0, 'nearTruth': 0, 'classified': 0, 'inside': 0,
               'leadFrames': 0, 'leadAgree': 0}
    rows = []
    tiles = []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        summary['samples'] += 1
        lines = consensus([corridor_of(engine, rgb) for rgb in frames_around(args.root, sample)])
        truth = [obj for obj in sample['objects'] if (obj['box'][3] - obj['box'][1]) * 720 >= 40]
        entry = {'sample': sample['id'], 'accepted': bool(lines),
                 'support': None if not lines else lines['support'],
                 'lines': None if not lines else {'left': lines['left'], 'right': lines['right']}}
        if lines:
            summary['accepted'] += 1
            inside = [obj for obj in truth if relation(obj['box'], lines) == 'inside']
            summary['nearTruth'] += len(truth)
            summary['classified'] += len(truth)
            summary['inside'] += len(inside)
            if inside:
                summary['leadFrames'] += 1
                lead = max(inside, key=lambda obj: obj['box'][3])
                entry['lead'] = {'bottom': round(lead['box'][3], 3)}
                phone = []
                folder = args.root / sample['sessionId']
                for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
                    item = json.loads(line)
                    if isinstance(item, dict) and int(item.get('sensorTimestampNs', 0)) == int(sample['phoneSensorTimestampNs']):
                        width, height = item['imageWidth'], item['imageHeight']
                        phone = [{'box': [b[0] / width, b[1] / height, b[2] / width, b[3] / height], 'score': b[4]}
                                 for b in item['vehicleBoxes']]
                        break
                phone_inside = [obj for obj in phone if relation(obj['box'], lines) == 'inside']
                if phone_inside:
                    phone_lead = max(phone_inside, key=lambda obj: obj['box'][3])
                    from review_phone_errors import iou
                    entry['phoneLeadIoU'] = round(iou(phone_lead['box'], lead['box']), 3)
                    summary['leadAgree'] += iou(phone_lead['box'], lead['box']) >= .3
        rows.append(entry)
        if lines and len(tiles) < 6:
            image = Image.open(args.dataset.parent / (sample['id'] + '.png')).convert('RGB')
            draw = ImageDraw.Draw(image)
            for step in range(450, 781, 5):
                y = step / 1000
                left = (lines['left']['slope'] * y + lines['left']['intercept']) * image.width
                right = (lines['right']['slope'] * y + lines['right']['intercept']) * image.width
                draw.ellipse((left - 3, y * image.height - 3, left + 3, y * image.height + 3), fill=(0, 255, 200))
                draw.ellipse((right - 3, y * image.height - 3, right + 3, y * image.height + 3), fill=(0, 255, 200))
            for obj in truth:
                box = obj['box']
                colour = (255, 210, 0) if relation(box, lines) == 'inside' else (150, 150, 150)
                draw.rectangle([box[0] * image.width, box[1] * image.height,
                                box[2] * image.width, box[3] * image.height], outline=colour, width=3)
            tiles.append(image.resize((640, 360)))
    report = {'widthRow': WIDTH_ROW, 'maxSpread': MAX_SPREAD, 'minAgree': MIN_AGREE,
              'summary': summary, 'samples': rows}
    (args.output / 'corridor-v2.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    if tiles:
        canvas = Image.new('RGB', (640 * 2, 360 * ((len(tiles) + 1) // 2)), '#111')
        for index, tile in enumerate(tiles):
            canvas.paste(tile, ((index % 2) * 640, (index // 2) * 360))
        canvas.save(args.output / 'corridor-v2.jpg', quality=88)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
