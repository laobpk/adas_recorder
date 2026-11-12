"""Feasibility probe: can current lane candidates identify the ego-lane lead vehicle?

This does not claim an ego lane. It asks, on the 30 evaluated frames, how often the
existing boundary-pair evidence (lane_relation.boundary_pair) is available at a
near vehicle's contact row, how many near vehicles it classifies, and whether the
phone's saved boxes select the same lead vehicle as the human truth.

Lane inference runs on the PC model here; the phone does not save lane output yet,
so this is an offline ADAS-relevance probe, not a phone result.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import lane_relation
from perception import Engine

PARAMS = {'threshold': .35, 'roiTop': .35, 'roiBottom': .88}
NEAR = 40


def stable_pair(polygons, y):
    rows = [lane_relation.boundary_pair(polygons, y + delta) for delta in (-.01, 0, .01)]
    if any(row is None for row in rows):
        return None
    if len({tuple(row['polygonIds']) for row in rows}) != 1:
        return None
    if any(abs(row[k] - rows[1][k]) > .04 for row in rows for k in ('left', 'right')):
        return None
    return rows[1]


def relation(box, pair):
    a, c = box[0], box[2]
    lo, hi = a + .2 * (c - a), c - .2 * (c - a)
    if lo >= pair['left'] and hi <= pair['right']:
        return 'inside'
    if hi < pair['left']:
        return 'left'
    if lo > pair['right']:
        return 'right'
    return 'crosses'


def iou(a, b):
    inter = max(0., min(a[2], b[2]) - max(a[0], b[0])) * max(0., min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.


def contact(box):
    return ((box[0] + box[2]) / 2, box[3])


def inside(point, box, tol=.01):
    return box[0] - tol <= point[0] <= box[2] + tol and box[1] - tol <= point[1] <= box[3] + tol


def phone_boxes(root, sample):
    folder = root / sample['sessionId']
    for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
        item = json.loads(line)
        if isinstance(item, dict) and int(item.get('sensorTimestampNs', 0)) == int(sample['phoneSensorTimestampNs']):
            width, height = item['imageWidth'], item['imageHeight']
            return [{'box': [b[0] / width, b[1] / height, b[2] / width, b[3] / height], 'score': b[4]}
                    for b in item['vehicleBoxes']]
    return []


def classify(boxes, polygons):
    items = []
    for obj in boxes:
        d = obj['box'][3]
        if not .45 <= d <= .85:
            items.append({'box': obj['box'], 'relation': 'outside_rows'})
            continue
        pair = stable_pair(polygons, d)
        items.append({'box': obj['box'], 'pair': pair,
                      'relation': relation(obj['box'], pair) if pair else 'no_pair'})
    return items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    engine = Engine()

    summary = {'frames': 0, 'lanesAvailable': 0, 'nearTruth': 0, 'truthClassified': 0,
               'truthNoPair': 0, 'truthOutsideRows': 0, 'framesWithInside': 0,
               'leadFrames': 0, 'leadAgreement': 0, 'leadDisagreement': 0, 'leadMissed': 0,
               'phoneInsideFrames': 0}
    rows, tiles = [], []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        image = Image.open(args.dataset.parent / (sample['id'] + '.png')).convert('RGB')
        result = engine.infer(np.asarray(image), PARAMS)
        polygons = result['lanes']
        truth = [obj for obj in sample['objects'] if (obj['box'][3] - obj['box'][1]) * 720 >= NEAR]
        truth_items = classify(truth, polygons)
        phone_items = classify(phone_boxes(args.root, sample), polygons)
        summary['frames'] += 1
        summary['lanesAvailable'] += bool(polygons)
        summary['nearTruth'] += len(truth)
        summary['truthClassified'] += sum(1 for i in truth_items if i['relation'] in ('inside', 'left', 'right', 'crosses'))
        summary['truthNoPair'] += sum(1 for i in truth_items if i['relation'] == 'no_pair')
        summary['truthOutsideRows'] += sum(1 for i in truth_items if i['relation'] == 'outside_rows')
        truth_inside = [i for i in truth_items if i['relation'] == 'inside']
        phone_inside = [i for i in phone_items if i['relation'] == 'inside']
        summary['phoneInsideFrames'] += bool(phone_inside)
        record = {'sample': sample['id'], 'lanes': len(polygons), 'near': len(truth),
                  'truthClassified': sum(1 for i in truth_items if i['relation'] == 'inside'),
                  'phoneInside': len(phone_inside)}
        if truth_inside:
            summary['framesWithInside'] += 1
            lead = max(truth_inside, key=lambda i: i['box'][3])
            record['lead'] = [round(v, 3) for v in lead['box']]
            best = max(phone_items, key=lambda i: iou(i['box'], lead['box']), default=None)
            score = iou(best['box'], lead['box']) if best else 0
            detected = score >= .3 or (best is not None and inside(contact(best['box']), lead['box']))
            if detected:
                summary['leadFrames'] += 1
                phone_lead = max(phone_inside, key=lambda i: i['box'][3], default=None)
                same = phone_lead is not None and (iou(phone_lead['box'], lead['box']) >= .3 or
                                                   inside(contact(phone_lead['box']), lead['box']))
                if same:
                    summary['leadAgreement'] += 1
                else:
                    summary['leadDisagreement'] += 1
            else:
                summary['leadMissed'] += 1
        rows.append(record)
        if len(tiles) < 6 and truth_items:
            draw = ImageDraw.Draw(image)
            for item in truth_items:
                colour = {'inside': (255, 210, 0), 'crosses': (255, 120, 0)}.get(item['relation'], (140, 140, 140))
                box = item['box']
                draw.rectangle([box[0] * image.width, box[1] * image.height,
                                box[2] * image.width, box[3] * image.height], outline=colour, width=3)
                if item.get('pair'):
                    pair = item['pair']
                    draw.line([(pair['left'] * image.width, pair['y'] * image.height),
                               (pair['right'] * image.width, pair['y'] * image.height)], fill=(80, 200, 255), width=3)
            tiles.append(image.resize((640, 360)))

    result = {'params': PARAMS, 'nearHeightPx': NEAR, 'summary': summary, 'frames': rows,
              'probe': 'boundary-pair evidence at the vehicle contact row; not an ego lane or path'}
    (args.output / 'lead-probe.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    if tiles:
        canvas = Image.new('RGB', (640 * 2, 360 * ((len(tiles) + 1) // 2)), '#111')
        for index, tile in enumerate(tiles):
            canvas.paste(tile, ((index % 2) * 640, (index // 2) * 360))
        canvas.save(args.output / 'lead-probe.jpg', quality=88)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
