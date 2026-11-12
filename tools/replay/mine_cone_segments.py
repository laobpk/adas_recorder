"""Mine existing sessions for construction/cone segments with the experimental model.

Construction scenes cannot be scheduled, so the second sample has to come from the
footage already on disk. This samples each session every N seconds, runs the fixed
Coneslayer detector and reports time clusters with candidates. Candidate counts are
not accuracy: every frame still needs a visual check.
"""
import argparse
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw

from experiment_cones import ConeDetector

STEP = 15.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--sessions', nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--step', type=float, default=STEP)
    parser.add_argument('--threshold', type=float, default=.54)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    model = Path(__file__).resolve().parent / 'models/coneslayer-experiment/coneslayer-simplified.onnx'
    engine = ConeDetector(model)

    summary = {}
    for session in args.sessions:
        folder = args.root / session
        container = av.open(str(folder / 'camera.mp4'))
        stream = container.streams.video[0]
        time_base = float(stream.time_base)
        duration = float(stream.duration * stream.time_base)
        rows, tiles = [], []
        target = args.step / 2
        while target < duration - 1:
            container.seek(max(0, int((target - 0.4) / time_base)), stream=stream, backward=True)
            frame, best = None, 1e9
            for candidate in container.decode(stream):
                stamp = float(candidate.pts * time_base)
                if abs(stamp - target) < best:
                    frame, best = candidate, abs(stamp - target)
                if stamp > target + 0.2:
                    break
            if frame is not None:
                rgb = frame.to_ndarray(format='rgb24')
                objects = engine.infer(rgb, args.threshold)
                rows.append({'target': round(target, 2), 'time': round(float(frame.pts * time_base), 3),
                             'count': len(objects), 'scores': [round(o['score'], 3) for o in objects]})
                if len(objects) >= 2:
                    tile = Image.fromarray(rgb).resize((480, 270))
                    draw = ImageDraw.Draw(tile)
                    for obj in objects:
                        x1, y1, x2, y2 = [obj['box'][i] * (480 if i % 2 == 0 else 270) for i in range(4)]
                        draw.rectangle([x1, y1, x2, y2], outline='orange', width=2)
                    draw.text((4, 4), f"{target:.0f}s {len(objects)} boxes", fill='yellow')
                    tiles.append(tile)
            target += args.step
        container.close()
        busy = [row for row in rows if row['count'] >= 1]
        clusters = []
        for row in busy:
            if clusters and row['target'] - clusters[-1][-1]['target'] <= 45:
                clusters[-1].append(row)
            else:
                clusters.append([row])
        summary[session] = {
            'duration': round(duration, 1), 'samples': len(rows),
            'withCandidates': len(busy),
            'clusters': [{'start': c[0]['target'], 'end': c[-1]['target'], 'frames': len(c),
                          'maxCount': max(r['count'] for r in c)} for c in clusters],
        }
        (args.output / f'{session}.json').write_text(
            json.dumps({'session': session, 'threshold': args.threshold, 'step': args.step,
                        'samples': rows, 'clusters': summary[session]['clusters']},
                       ensure_ascii=False, indent=2), encoding='utf-8')
        if tiles:
            columns = 4
            sheet = Image.new('RGB', (480 * columns, 270 * ((len(tiles) + columns - 1) // columns)), '#111')
            for index, tile in enumerate(tiles[:40]):
                sheet.paste(tile, ((index % columns) * 480, (index // columns) * 270))
            sheet.save(args.output / f'{session}-sheet.jpg', quality=88)
        print(session, summary[session], flush=True)
    (args.output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
