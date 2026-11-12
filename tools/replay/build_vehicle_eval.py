"""Extract clean evaluation frames; never seed human truth from predictions."""
import argparse
import hashlib
import json
from pathlib import Path

from perception import signature, write_json

CASES = [
    ('day', '20261016_073745', '3b693d61-36b1-4582-bea6-97df80ea0dba', [752, 755, 760, 765, 770, 775]),
    ('night', '20261016_181748', 'da6818af-918f-4703-aafc-028a66df564a', [752, 755.38, 758, 761, 764, 770]),
]


def main():
    import av
    from PIL import Image, ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('Use a new output directory; existing annotations must not be overwritten')
    args.output.mkdir(parents=True)
    dataset = {'schemaVersion': 1, 'scope': 'all_visible_motor_vehicles',
               'selection': 'Diagnostic development set, not held-out validation; severe rainy blur excluded',
               'samples': []}
    sheet = Image.new('RGB', (1280, 6*390), '#171717')
    for col, (name, session, identifier, times) in enumerate(CASES):
        run = json.loads((args.root/'.adas-analysis/perception'/session/(identifier+'.json')).read_text(encoding='utf-8'))
        if signature(args.root/session) != run['sourceSignature']:
            raise ValueError('Source changed')
        with av.open(str(args.root/session/'camera.mp4')) as container:
            stream = container.streams.video[0]
            zero = float((stream.start_time or 0)*stream.time_base)
            for row, requested in enumerate(times):
                target = min(run['frames'], key=lambda f: abs(f['time']-requested))['time']
                container.seek(int((target+zero)/stream.time_base), stream=stream, backward=True)
                for frame in container.decode(video=0):
                    if frame.pts is None:
                        continue
                    t = float(frame.pts*frame.time_base)-zero
                    if t >= target-1e-6:
                        break
                else:
                    raise ValueError('Frame unavailable')
                if abs(t-target) > 1e-6:
                    raise ValueError('Exact frame unavailable')
                identifier = f'{name}-{row+1:02d}'
                path = args.output/(identifier+'.png')
                rgb = frame.to_image()
                rgb.save(path)
                sheet.paste(rgb.resize((640, 360)), (640*col, 390*row+30))
                ImageDraw.Draw(sheet).text((640*col+8, 390*row+8), f'{identifier} | {target:.6f}s', fill='white')
                dataset['samples'].append({'id': identifier, 'sessionId': session, 'time': target,
                    'image': path.name, 'imageSha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                    'imageSize': run['imageSize'], 'sourceSignature': run['sourceSignature'],
                    'status': 'pending', 'exhaustive': False, 'reviewer': '', 'objects': []})
    write_json(args.output/'annotations.json', dataset)
    sheet.save(args.output/'contact-sheet.jpg', quality=92)
    print(f'Created {len(dataset["samples"])} pending samples')


if __name__ == '__main__':
    main()
