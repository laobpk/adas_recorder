"""Explain the phone evaluation FPs/FNs: crops, nearest-truth IoU and contact sheets."""
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

from refinement import iou


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def match(truth, predicted, threshold=.5):
    unmatched = set(range(len(truth)))
    pairs, false_positives = [], []
    for index, obj in enumerate(sorted(predicted, key=lambda o: o['score'], reverse=True)):
        best, best_iou = None, 0.0
        for candidate in unmatched:
            value = iou(obj['box'], truth[candidate]['box'])
            if value > best_iou:
                best, best_iou = candidate, value
        if best is not None and best_iou >= threshold:
            unmatched.remove(best)
            pairs.append((best, obj, best_iou))
        else:
            false_positives.append((obj, best_iou, best))
    false_negatives = [truth[i] for i in sorted(unmatched)]
    return pairs, false_positives, false_negatives


def crop(image, box, pad=60):
    width, height = image.size
    x1 = max(0, int(box[0] * width) - pad)
    y1 = max(0, int(box[1] * height) - pad)
    x2 = min(width, int(box[2] * width) + pad)
    y2 = min(height, int(box[3] * height) + pad)
    return image.crop((x1, y1, x2, y2)), (x1, y1, x2, y2)


def draw(tile, color, label):
    ImageDraw.Draw(tile).text((4, 4), label, fill=color)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = load(args.dataset)

    fp_tiles, fn_tiles, fp_rows, fn_rows = [], [], [], []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        folder = args.root / sample['sessionId']
        records = {}
        for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if isinstance(row, dict) and 'vehicleBoxes' in row:
                records[int(row['sensorTimestampNs'])] = row
        record = records[int(sample['phoneSensorTimestampNs'])]
        width, height = record['imageWidth'], record['imageHeight']
        predicted = []
        for x1, y1, x2, y2, score in record['vehicleBoxes']:
            predicted.append({'box': [x1 / width, y1 / height, x2 / width, y2 / height], 'score': score})
        image = Image.open(args.dataset.parent / (sample['id'] + '.png')).convert('RGB')
        pairs, false_positives, false_negatives = match(sample['objects'], predicted)
        for order, (obj, best_iou, best) in enumerate(false_positives, start=1):
            tile, area = crop(image, obj['box'])
            draw(tile, '#ff7043', f"{sample['id']} FP{order} score {obj['score']:.2f} maxTruthIoU {best_iou:.2f}")
            path = args.output / f"fp-{sample['id']}-{order:02d}.png"
            tile.save(path)
            fp_tiles.append(tile.resize((240, 135)))
            fp_rows.append({'sample': sample['id'], 'scenario': sample['scenario'], 'order': order,
                            'score': round(obj['score'], 3), 'maxTruthIou': round(best_iou, 3),
                            'sizePx': [round((obj['box'][2] - obj['box'][0]) * image.width),
                                       round((obj['box'][3] - obj['box'][1]) * image.height)],
                            'crop': path.name})
        for order, obj in enumerate(false_negatives, start=1):
            tile, area = crop(image, obj['box'])
            draw(tile, '#4fc3f7', f"{sample['id']} FN{order}")
            path = args.output / f"fn-{sample['id']}-{order:02d}.png"
            tile.save(path)
            fn_tiles.append(tile.resize((240, 135)))
            fn_rows.append({'sample': sample['id'], 'scenario': sample['scenario'], 'order': order,
                            'sizePx': [round((obj['box'][2] - obj['box'][0]) * image.width),
                                       round((obj['box'][3] - obj['box'][1]) * image.height)],
                            'crop': path.name})

    def sheet(tiles, name, color):
        columns = 5
        cell_w, cell_h = 240, 135
        rows = (len(tiles) + columns - 1) // columns
        canvas = Image.new('RGB', (columns * cell_w, rows * cell_h), '#111')
        for index, tile in enumerate(tiles):
            canvas.paste(tile, ((index % columns) * cell_w, (index // columns) * cell_h))
        canvas.save(args.output / name, quality=88)

    sheet(fp_tiles, 'fp-sheet.jpg', '#ff7043')
    sheet(fn_tiles, 'fn-sheet.jpg', '#4fc3f7')
    summary = {
        'falsePositives': len(fp_rows),
        'falseNegatives': len(fn_rows),
        'likelyDuplicates': sum(1 for r in fp_rows if r['maxTruthIou'] >= 0.5),
        'partialOverlap': sum(1 for r in fp_rows if 0.3 <= r['maxTruthIou'] < 0.5),
        'noNearbyTruth': sum(1 for r in fp_rows if r['maxTruthIou'] < 0.3),
        'fp': fp_rows,
        'fn': fn_rows,
    }
    (args.output / 'fp-fn-review.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: summary[k] for k in ('falsePositives', 'falseNegatives', 'likelyDuplicates',
                                              'partialOverlap', 'noNearbyTruth')}, indent=1))


if __name__ == '__main__':
    main()
