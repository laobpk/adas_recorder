"""Compare same-frame detector runs without treating an image ROI as ground truth."""
import argparse
import json
from pathlib import Path

from perception import signature


def compare(baseline, candidate, roi):
    if baseline['sourceSignature'] != candidate['sourceSignature']:
        raise ValueError('Source signatures differ')
    if baseline['modelSha256'] != candidate['modelSha256']:
        raise ValueError('Models differ')
    if baseline.get('postprocess') or candidate.get('postprocess'):
        raise ValueError('Use raw predictions')
    a, b = baseline['frames'], candidate['frames']
    if len(a) != len(b) or any(abs(x['time']-y['time']) > 1e-6 for x, y in zip(a, b)):
        raise ValueError('Comparison requires identical sampled timestamps')
    def in_roi(obj):
        x1, y1, x2, y2 = obj['box']
        return (obj['classId'] in (2, 5, 7) and
                roi[0] <= (x1+x2)/2 <= roi[2] and
                roi[1] <= (y1+y2)/2 <= roi[3])
    rows = [{'time': x['time'], 'baseline': [o for o in x['objects'] if in_roi(o)],
             'candidate': [o for o in y['objects'] if in_roi(o)]} for x, y in zip(a, b)]
    return {'baselineId': baseline['id'], 'candidateId': candidate['id'],
            'roi': roi, 'warning': 'ROI hits are not target identity or detection accuracy.',
            'frameCount': len(rows),
            'baselineRoiHitFrames': sum(bool(r['baseline']) for r in rows),
            'candidateRoiHitFrames': sum(bool(r['candidate']) for r in rows),
            'rows': rows}


def main():
    import av
    from PIL import Image, ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--roi', nargs=4, type=float, required=True)
    parser.add_argument('--times', nargs='+', type=float, required=True)
    args = parser.parse_args()
    a, b = [json.loads(p.read_text(encoding='utf-8')) for p in (args.baseline, args.candidate)]
    if a['sourceSignature'] != signature(args.session):
        raise ValueError('Source has changed')
    summary = compare(a, b, args.roi)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/'comparison.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    sheet = Image.new('RGB', (1280, 390*len(args.times)), '#141414')
    with av.open(str(args.session/'camera.mp4')) as container:
        stream = container.streams.video[0]
        zero = float((stream.start_time or 0)*stream.time_base)
        for row, t in enumerate(args.times):
            index = min(range(len(a['frames'])), key=lambda i: abs(a['frames'][i]['time']-t))
            target = a['frames'][index]['time']
            container.seek(int((target+zero)/stream.time_base), stream=stream, backward=True)
            for frame in container.decode(video=0):
                if frame.pts is not None and float(frame.pts*frame.time_base)-zero >= target-1e-6:
                    break
            else:
                raise ValueError('Frame unavailable')
            for col, result in enumerate((a, b)):
                panel = frame.to_image().resize((640, 360))
                draw = ImageDraw.Draw(panel)
                for obj in result['frames'][index]['objects']:
                    box = [obj['box'][0]*640, obj['box'][1]*360, obj['box'][2]*640, obj['box'][3]*360]
                    draw.rectangle(box, outline='#ffdf50', width=2)
                    draw.text((box[0], max(0, box[1]-12)), f"{obj['classId']} {obj['score']:.2f}", fill='#ffdf50')
                sheet.paste(panel, (col*640, row*390+30))
                mode = result.get('experiment', {}).get('kind', 'full_frame')
                ImageDraw.Draw(sheet).text((col*640+8, row*390+8),
                    f"{target:.3f}s | {mode} | threshold={result['params']['threshold']} | 2=car, 7=truck", fill='white')
    sheet.save(args.output/'comparison.jpg', quality=92)
    print(json.dumps({k: v for k, v in summary.items() if k != 'rows'}))


if __name__ == '__main__':
    main()
