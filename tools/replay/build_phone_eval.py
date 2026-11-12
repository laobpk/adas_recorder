"""Build the phone evaluation set: clean frames at exact phone analysis timestamps.

No predictions are drawn and no boxes are pre-filled, so the annotation cannot be
anchored by the model. Each sample keeps the phone sensor timestamp that produced
it, which is what makes the later scoring a phone-accuracy measurement instead of
a PC rerun measurement.
"""
import argparse
import bisect
import csv
import hashlib
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw

import perception

# prefix, session, scenario, quantile frames, extra anchor seconds (source time)
# Phone box logs exist only from schemaVersion 2 (2026-11-02) onwards; the 10-31
# session stores counts only, so it cannot be scored against saved phone boxes.
PLAN = [
    ('1103am', '20261103_073507', 'day', 9, [2204.0]),
    ('1104am', '20261104_073801', 'day', 8, []),
    ('1103pm', '20261103_211511', 'night', 12, []),
]


def quantile_indices(size, count):
    if count > size:
        raise ValueError('not enough observations')
    return [min(size - 1, max(0, round((k + 0.5) * size / count - 0.5))) for k in range(count)]


def nearest_record(records, target):
    keys = [r['_target'] for r in records]
    index = bisect.bisect_left(keys, target)
    candidates = [i for i in (index - 1, index) if 0 <= i < len(records)]
    best = min(candidates, key=lambda i: abs(records[i]['_target'] - target))
    return records[best]


def frame_at(container, target):
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    container.seek(max(0, int((target - 0.30) / time_base)), stream=stream, backward=True)
    best, delta = None, float('inf')
    for frame in container.decode(stream):
        stamp = float(frame.pts * time_base)
        if abs(stamp - target) < delta:
            best, delta = frame, abs(stamp - target)
        if stamp > target + 0.20:
            break
    if best is None:
        raise ValueError('frame unavailable at ' + str(target))
    return best, delta


def build(root, output):
    if output.exists() and any(output.iterdir()):
        raise ValueError('Use a new output directory; existing annotations must not be overwritten')
    output.mkdir(parents=True, exist_ok=True)
    dataset = {
        'schemaVersion': 1,
        'scope': 'all_visible_motor_vehicles',
        'evaluationTarget': 'phone',
        'predictionLog': 'perception.jsonl',
        'selection': ('Independent phone evaluation set: evenly spaced phone analysis timestamps per '
                      'session plus one construction anchor; clean frames, no predictions drawn. '
                      'Not used for tuning.'),
        'samples': [],
    }
    tiles = []
    for prefix, session, scenario, count, anchors in PLAN:
        folder = root / session
        records = [json.loads(line) for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines()]
        records = [r for r in records if isinstance(r, dict) and 'vehicleBoxes' in r]
        callbacks = list(csv.DictReader((folder / 'camera_timestamps.csv').open(encoding='utf-8')))
        origin = int(callbacks[0]['sensor_timestamp_ns'])
        records.sort(key=lambda r: r['sensorTimestampNs'])
        for record in records:
            record['_target'] = (record['sensorTimestampNs'] - origin) / 1e9
        signature = perception.signature(folder)
        chosen = [records[i] for i in quantile_indices(len(records), count)]
        for anchor in anchors:
            chosen.append(nearest_record(records, anchor))
        chosen = sorted({r['sensorTimestampNs']: r for r in chosen}.values(), key=lambda r: r['sensorTimestampNs'])
        container = av.open(str(folder / 'camera.mp4'))
        for number, record in enumerate(chosen, start=1):
            frame, delta = frame_at(container, record['_target'])
            image = frame.to_image()
            identifier = f'{prefix}-{number:02d}'
            path = output / (identifier + '.png')
            image.save(path)
            dataset['samples'].append({
                'id': identifier,
                'sessionId': session,
                'scenario': scenario,
                'time': round(record['_target'], 6),
                'phoneSensorTimestampNs': record['sensorTimestampNs'],
                'image': path.name,
                'imageSha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'imageSize': [image.width, image.height],
                'sourceSignature': signature,
                'matchErrorMs': round(delta * 1000, 2),
                'status': 'pending',
                'exhaustive': False,
                'reviewer': '',
                'notes': '',
                'objects': [],
            })
            tile = image.resize((320, 180))
            ImageDraw.Draw(tile).text((4, 4), f'{identifier} {record["_target"]:.1f}s', fill='white')
            tiles.append(tile)
        container.close()
        print(session, 'selected', len(chosen), 'median match error ms',
              sorted(s['matchErrorMs'] for s in dataset['samples'] if s['sessionId'] == session)[len(chosen) // 2])
    sheet = Image.new('RGB', (320 * 5, 186 * ((len(tiles) + 4) // 5)), '#111')
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % 5) * 320, (index // 5) * 186))
    sheet.save(output / 'contact-sheet.jpg', quality=90)
    (output / 'annotations.json').write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding='utf-8')
    print('samples', len(dataset['samples']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.root, args.output)


if __name__ == '__main__':
    main()
