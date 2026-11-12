"""Render validation events with the fixed boundaries and the PC fitted lines."""
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw
import numpy as np

import hug_boundary as hb
import shadow_ldw as sl
import validate_corridor as vc

OUT = hb.ROOT / 'reports/20261108_corridor_validation/frames'
SESSION = hb.ROOT.parent / '20261104_073801'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.loads((hb.ROOT / 'reports/20261108_corridor_validation/summary.json').read_text(encoding='utf-8'))
    highway = [item for item in data['windows'] if item['label'] == 'highway'][0]
    events = highway['events'][:8]
    with av.open(str(SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, event in enumerate(events, 1):
            time = event['start']
            container.seek(int(max(0.0, time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
            best, delta = None, 1e9
            for frame in container.decode(stream):
                pts = float(frame.pts * stream.time_base)
                if abs(pts - time) < delta:
                    best, delta = frame, abs(pts - time)
                if pts > time + 0.07:
                    break
            if best is None:
                continue
            image = Image.fromarray(best.to_ndarray(format='rgb24'))
            rows = vc.lane_rows(ort_session, best.to_ndarray(format='rgb24'))
            fits = {side: sl.fit_side(rows, sl.SIDES[side], side)[0] for side in ('left', 'right')}
            drawer = ImageDraw.Draw(image)
            for y in np.arange(0.58, 0.84, 0.01):
                for side, color in (('left', (0, 255, 0)), ('right', (255, 0, 255))):
                    drawer.ellipse([hb.at(sl.SIDES[side], y) * 1280 - 3, y * 720 - 3,
                                    hb.at(sl.SIDES[side], y) * 1280 + 3, y * 720 + 3], fill=color)
                if fits['left']:
                    drawer.ellipse([hb.at(fits['left'], y) * 1280 - 3, y * 720 - 3,
                                    hb.at(fits['left'], y) * 1280 + 3, y * 720 + 3], fill=(255, 220, 0))
                if fits['right']:
                    drawer.ellipse([hb.at(fits['right'], y) * 1280 - 3, y * 720 - 3,
                                    hb.at(fits['right'], y) * 1280 + 3, y * 720 + 3], fill=(0, 200, 255))
            name = f'{index:02d}-{event["side"]}-{time:.0f}.png'
            image.save(OUT / name)
            print('saved', name)


if __name__ == '__main__':
    import onnxruntime as ort
    ort_session = ort.InferenceSession(str(vc.MODEL), providers=['CPUExecutionProvider'])
    main()
