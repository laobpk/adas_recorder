"""Overlay truth (green) and unmatched phone predictions (red) on each evaluated frame."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from review_phone_errors import match


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    tiles = []
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        folder = args.root / sample['sessionId']
        record = None
        for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if isinstance(row, dict) and int(row.get('sensorTimestampNs', 0)) == int(sample['phoneSensorTimestampNs']):
                record = row
                break
        if record is None:
            continue
        width, height = record['imageWidth'], record['imageHeight']
        predicted = [{'box': [b[0] / width, b[1] / height, b[2] / width, b[3] / height], 'score': b[4]}
                     for b in record['vehicleBoxes']]
        pairs, false_positives, false_negatives = match(sample['objects'], predicted)
        if not false_positives and not false_negatives:
            continue
        image = Image.open(args.dataset.parent / (sample['id'] + '.png')).convert('RGB')
        draw = ImageDraw.Draw(image)
        for obj in sample['objects']:
            x1, y1, x2, y2 = obj['box']
            draw.rectangle([x1 * image.width, y1 * image.height, x2 * image.width, y2 * image.height],
                           outline=(0, 220, 120), width=3)
        for obj, best_iou, _ in false_positives:
            x1, y1, x2, y2 = obj['box']
            draw.rectangle([x1 * image.width, y1 * image.height, x2 * image.width, y2 * image.height],
                           outline=(255, 70, 60), width=3)
            draw.text((x1 * image.width + 3, max(2, y1 * image.height - 12)),
                      f"FP {obj['score']:.2f}", fill=(255, 120, 100))
        for obj in false_negatives:
            x1, y1, x2, y2 = obj['box']
            draw.rectangle([x1 * image.width, y1 * image.height, x2 * image.width, y2 * image.height],
                           outline=(80, 200, 255), width=3)
        name = f"{sample['id']}-overlay.png"
        image.save(args.output / name)
        tiles.append((sample['id'], image.resize((640, 360))))
    columns = 3
    canvas = Image.new('RGB', (640 * columns, 360 * ((len(tiles) + columns - 1) // columns)), '#111')
    for index, (_, tile) in enumerate(tiles):
        canvas.paste(tile, ((index % columns) * 640, (index // columns) * 360))
    canvas.save(args.output / 'overlay-sheet.jpg', quality=88)
    print(json.dumps({'frames': len(tiles), 'sheet': str(args.output / 'overlay-sheet.jpg')}, indent=1))


if __name__ == '__main__':
    main()
