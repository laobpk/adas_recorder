"""Experimental appearance cues, never authoritative object types or speed limits."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from signal_color_baseline import color_evidence


POLICY = {'minimumSide': 12, 'aspectRange': [.65, 1.5],
          'minimumRingRed': .12, 'minimumWhiteCenter': .35,
          'minimumRingContrast': .06, 'minimumRedSectors': 6}


def appearance(rgb):
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8 or not rgb.size:
        raise ValueError('Nonempty uint8 RGB required')
    h, w = rgb.shape[:2]
    result = {'typeCue': 'unknown', 'objectType': 'unknown',
              'applicability': 'unknown', 'effectiveSpeedLimitKmh': None,
              'colorEvidence': color_evidence(rgb), 'features': {}}
    if min(h, w) < POLICY['minimumSide']:
        result['reason'] = 'too_small'
        return result
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue, sat, val = cv2.split(hsv)
    red = ((hue <= 12) | (hue >= 168)) & (sat >= 65) & (val >= 65)
    white = (sat <= 100) & (val >= 100)
    yy, xx = np.mgrid[:h, :w]
    x = (xx + .5 - w / 2) / (w / 2)
    y = (yy + .5 - h / 2) / (h / 2)
    radius = np.sqrt(x*x + y*y)
    center = radius <= .5
    ring = (radius >= .55) & (radius <= .95)
    ring_red = float(red[ring].mean())
    center_red = float(red[center].mean())
    center_white = float(white[center].mean())
    sector = np.floor((np.arctan2(y, x) + np.pi) / (2*np.pi) * 8).astype(int) % 8
    sectors = sum(float(red[ring & (sector == i)].mean()) >= .1 for i in range(8))
    result['features'] = dict(ringRed=ring_red, centerRed=center_red,
                              centerWhite=center_white, redSectors=sectors, aspect=w/h)
    has_ring = (POLICY['aspectRange'][0] <= w/h <= POLICY['aspectRange'][1]
                and ring_red >= POLICY['minimumRingRed']
                and center_white >= POLICY['minimumWhiteCenter']
                and ring_red-center_red >= POLICY['minimumRingContrast']
                and sectors >= POLICY['minimumRedSectors'])
    result['typeCue'] = 'red_ring_white_center' if has_ring else 'unknown'
    result['reason'] = 'appearance_only' if has_ring else 'insufficient_ring_structure'
    # A green/red/yellow blob alone must not become a traffic light classification.
    return result


def evaluate(path):
    raw = path.read_bytes()
    doc = json.loads(raw)
    rows, crops = [], []
    review_path = path.parent / 'visual-review.json'
    reviews = {}
    if review_path.exists():
        reviews = {r['caseId']: r for r in json.loads(review_path.read_text(encoding='utf-8'))['records']}
    for case in doc['cases']:
        source = case['frame'] if 'frame' in case else case['context'][1]
        if not math.isfinite(case['time']) or abs(source['actualTime']-case['time']) > 1e-5:
            raise ValueError('Frame time mismatch')
        image_path = path.parent / source['image']
        if hashlib.sha256(image_path.read_bytes()).hexdigest() != source['imageSha256']:
            raise ValueError('Image changed')
        a,b,c,d = case['box']
        if not 0 <= a < c <= 1 or not 0 <= b < d <= 1:
            raise ValueError('Invalid crop')
        image = Image.open(image_path).convert('RGB')
        w,h = image.size
        bounds = (math.floor(a*w), math.floor(b*h), math.ceil(c*w), math.ceil(d*h))
        crop = image.crop(bounds)
        row = dict(appearance(np.asarray(crop)), caseId=case['id'],
                   sessionId=case['sessionId'], time=case['time'], cropPixels=bounds,
                   imageSha256=source['imageSha256'],
                   assistantReview=reviews.get(case['id']))
        rows.append(row)
        crops.append(crop)
    return {'input': str(path.resolve()), 'inputSha256': hashlib.sha256(raw).hexdigest(),
            'rows': rows}, crops


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('cases', type=Path, nargs='+')
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('Output exists')
    datasets, tiles = [], []
    for index, path in enumerate(args.cases):
        dataset, crops = evaluate(path)
        datasets.append(dataset)
        for row, crop in zip(dataset['rows'], crops):
            tile = Image.new('RGB', (250, 200), 'white')
            crop.thumbnail((160, 130))
            # Nearest-neighbor zoom is diagnostic only; input features use original pixels.
            factor = min(160/crop.width, 130/crop.height)
            crop = crop.resize((round(crop.width*factor), round(crop.height*factor)), Image.Resampling.NEAREST)
            tile.paste(crop, (5, 5))
            draw = ImageDraw.Draw(tile)
            draw.text((5, 140), f'{index}: {row["caseId"]}', fill='black')
            draw.text((5, 158), row['typeCue'], fill='black')
            review = row['assistantReview']
            draw.text((5, 176), review['kind'] if review else 'unreviewed', fill='black')
            tiles.append(tile)
    sheet = Image.new('RGB', (1000, math.ceil(len(tiles)/4)*200), '#dddddd')
    for i,tile in enumerate(tiles):
        sheet.paste(tile, ((i%4)*250, (i//4)*200))
    args.output.mkdir(parents=True)
    sheet.save(args.output/'contact.png')
    (args.output/'results.json').write_text(json.dumps({
        'policy': POLICY, 'scope': 'Development appearance experiment, no validated type classifier',
        'datasets': datasets}, ensure_ascii=False, indent=2), encoding='utf-8')
    for dataset in datasets:
        print(json.dumps({'input':dataset['input'], 'count':len(dataset['rows']),
            'ringCues':[r['caseId'] for r in dataset['rows'] if r['typeCue']!='unknown']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
