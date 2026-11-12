"""Export unlabeled signal and unstable-small-vehicle cases, never training truth."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from audit_detection_stability import audit
from evaluate_vehicles import box_valid
from perception import signature, write_json
from refinement import iou


def select_cases(run, night=False, limit=12, all_vehicle_sizes=False, balanced_time=False):
    if run.get('status') != 'complete' or limit < 1:
        raise ValueError('Complete run and positive limit required')
    candidates = []
    for frame in run['frames']:
        for obj in frame['objects']:
            if obj['classId'] == 9 and box_valid(obj['box']):
                candidates.append({'kind': 'signal_or_sign_candidate', 'time': frame['time'],
                                   'box': obj['box'], 'score': obj['score']})
    if night:
        for event in audit(run)['events']:
            box = event.get('box', event.get('beforeBox'))
            width = (box[2]-box[0])*run['imageSize'][0]
            if all_vehicle_sizes or width < 32:
                prefix = 'vehicle_' if all_vehicle_sizes else 'small_vehicle_'
                candidates.append(dict(event, kind=prefix+event['kind'], box=box,
                                       widthPixels=width))
    ordered = sorted(candidates, key=lambda x: (x['time'], x['kind']))
    if balanced_time and ordered:
        # Round-robin by event type and five-second window, avoiding early-frame bias.
        ranks, ranked = Counter(), []
        origin = run['frames'][0]['time']
        for item in ordered:
            bucket = int((item['time']-origin)//5)
            key = (bucket, item['kind'])
            ranked.append((ranks[key], bucket, item['kind'], item))
            ranks[key] += 1
        ordered = [row[3] for row in sorted(ranked, key=lambda row: row[:3])]
    selected, counts = [], Counter()
    for item in ordered:
        group = 'signal' if item['kind'].startswith('signal') else 'vehicle'
        if counts[group] >= limit:
            continue
        # Deduplicate nearby same-region candidates, not vehicle identities.
        if any((other['kind'].startswith('signal') == item['kind'].startswith('signal'))
               and abs(other['time']-item['time']) < 2 and iou(other['box'], item['box']) >= .2
               for other in selected):
            continue
        selected.append(item)
        counts[group] += 1
    return selected


def extract(container, stream, target):
    zero = float((stream.start_time or 0)*stream.time_base)
    container.seek(int((target+zero)/stream.time_base), stream=stream, backward=True)
    for frame in container.decode(video=0):
        if frame.pts is not None:
            actual = float(frame.pts*frame.time_base)-zero
            if actual >= target-1e-5:
                if actual-target > .15:
                    raise ValueError('Decoded frame too far from requested time')
                return frame.to_image(), actual
    raise ValueError('Missing source frame')


def main():
    import av
    from PIL import Image, ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', nargs='+', type=Path)
    parser.add_argument('--night-session', action='append', default=[])
    parser.add_argument('--all-vehicle-sizes', action='store_true')
    parser.add_argument('--limit', type=int, default=12)
    parser.add_argument('--balanced-time', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    records, inputs = [], []
    for path in args.runs:
        run = json.loads(path.read_text(encoding='utf-8'))
        folder = (args.root/run['sessionId']).resolve()
        if folder.parent != args.root.resolve() or signature(folder) != run['sourceSignature']:
            raise ValueError('Invalid session or changed source')
        inputs.append({'runId': run['id'], 'sessionId': run['sessionId'],
                       'jsonSha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                       'sourceSignature': run['sourceSignature']})
        with av.open(str(folder/'camera.mp4')) as container:
            stream = container.streams.video[0]
            for case in select_cases(run, run['sessionId'] in args.night_session,
                                     args.limit, args.all_vehicle_sizes, args.balanced_time):
                identifier = f'case-{len(records)+1:03d}'
                sheet = Image.new('RGB', (960, 530), '#171717')
                draw = ImageDraw.Draw(sheet)
                draw.text((8, 8), f'{identifier} | {run["sessionId"]} | {case["kind"]} | UNVERIFIED', fill='white')
                samples = []
                for index, offset in enumerate((-.2, 0, .2)):
                    target = max(0, case['time']+offset)
                    image, actual = extract(container, stream, target)
                    w,h = image.size
                    if [w,h] != run['imageSize']:
                        raise ValueError('Image size mismatch')
                    raw_name = f'{identifier}-{index}.jpg'
                    image.save(args.output/raw_name, quality=95)
                    a,b,c,d = case['box']
                    marked = image.copy()
                    ImageDraw.Draw(marked).rectangle((a*w,b*h,c*w,d*h), outline='#ffdc54', width=2)
                    sheet.paste(marked.resize((320,180)), (index*320,50))
                    crop_box = (max(0,int(a*w)-32), max(0,int(b*h)-32), min(w,int(c*w)+32), min(h,int(d*h)+32))
                    patch = image.crop(crop_box)
                    patch.thumbnail((310,250))
                    sheet.paste(patch, (index*320+(320-patch.width)//2,260))
                    draw.text((index*320+8,32), f'{actual:.3f}s ({offset:+.1f}s)', fill='white')
                    samples.append({'requestedTime': target, 'actualTime': actual, 'image': raw_name,
                                    'imageSha256': hashlib.sha256((args.output/raw_name).read_bytes()).hexdigest()})
                draw.text((8, 514), 'Yellow: fixed reference region, NOT a tracked box. Patches are native scale or reduced.', fill='white')
                sheet.save(args.output/f'{identifier}.jpg', quality=93)
                records.append(dict(case, id=identifier, sessionId=run['sessionId'], runId=run['id'],
                                    status='unverified', groundTruth=False, context=samples, contactSheet=f'{identifier}.jpg'))
    write_json(args.output/'cases.json', {'schemaVersion': 1, 'purpose': 'Unverified diagnostic mining; not exhaustive or training labels',
                                         'selection': {'allVehicleSizes': args.all_vehicle_sizes, 'balancedTime': args.balanced_time,
                                                       'limitPerGroup': args.limit, 'nightSessions': args.night_session},
                                         'inputs': inputs, 'cases': records})
    print(json.dumps({'cases': len(records), 'kinds': dict(Counter(c['kind'] for c in records))}))


if __name__ == '__main__':
    main()
