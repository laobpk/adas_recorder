"""Check whether a dedicated traffic-light model explains existing cone detections."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from adas_api import decode
from experiment_cones import ConeDetector

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / 'tools/replay/models'
SIDE = 960
LIGHT_THRESHOLD = .35
CONE_THRESHOLD = .50


class LightDetector:
    def __init__(self, model):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model), options, providers=['CPUExecutionProvider'])
        self.input_name = self.session.get_inputs()[0].name
        grids, strides = [], []
        for step in (8, 16, 32):
            y, x = np.mgrid[:SIDE // step, :SIDE // step]
            grids.append(np.stack((x, y), axis=-1).reshape(-1, 2))
            strides.append(np.full((x.size, 1), step))
        self.grid = np.concatenate(grids)
        self.strides = np.concatenate(strides)

    def infer(self, rgb):
        height, width = rgb.shape[:2]
        scale = min(SIDE / width, SIDE / height)
        resized = cv2.resize(rgb[:, :, ::-1], (int(width * scale), int(height * scale)))
        canvas = np.full((SIDE, SIDE, 3), 114, np.float32)
        canvas[:resized.shape[0], :resized.shape[1]] = resized
        tensor = np.ascontiguousarray(canvas.transpose(2, 0, 1)[None])
        raw = self.session.run(None, {self.input_name: tensor})[0][0]
        if raw.shape != (len(self.grid), 8) or not np.isfinite(raw).all():
            raise ValueError('Unexpected traffic-light model output')
        boxes = raw[:, :4].copy()
        boxes[:, :2] = (boxes[:, :2] + self.grid) * self.strides
        boxes[:, 2:4] = np.exp(np.clip(boxes[:, 2:4], -20, 20)) * self.strides
        scores = raw[:, 4:5] * raw[:, 5:]
        ids, classes = np.where(scores > LIGHT_THRESHOLD)
        boxes = boxes[ids]
        boxes[:, :2] -= boxes[:, 2:4] / 2
        strengths = scores[ids, classes]
        keep = cv2.dnn.NMSBoxes(boxes.tolist(), strengths.tolist(), LIGHT_THRESHOLD, .7)
        results = []
        for i in np.asarray(keep).reshape(-1):
            x, y, w, h = boxes[i]
            bounds = [max(0., x / scale / width), max(0., y / scale / height),
                      min(1., (x + w) / scale / width), min(1., (y + h) / scale / height)]
            if bounds[0] < bounds[2] and bounds[1] < bounds[3]:
                results.append(dict(box=[float(v) for v in bounds], score=float(strengths[i]),
                                    classId=int(classes[i])))
        return results


def coverage(box, other):
    w = max(0, min(box[2], other[2]) - max(box[0], other[0]))
    h = max(0, min(box[3], other[3]) - max(box[1], other[1]))
    return w * h / ((box[2] - box[0]) * (box[3] - box[1]))


def context_crop(rgb, box):
    height, width = rgb.shape[:2]
    center_x, center_y = (box[0] + box[2]) / 2 * width, (box[1] + box[3]) / 2 * height
    extent = max((box[2] - box[0]) * width, (box[3] - box[1]) * height)
    side = max(256, round(8 * extent))
    x0, y0 = max(0, int(center_x - side / 2)), max(0, int(center_y - side / 2))
    x1, y1 = min(width, int(center_x + side / 2)), min(height, int(center_y + side / 2))
    return rgb[y0:y1, x0:x1], (x0, y0, x1, y1)


def remap(box, bounds, image_shape):
    height, width = image_shape[:2]
    x0, y0, x1, y1 = bounds
    return [(x0 + box[0] * (x1 - x0)) / width, (y0 + box[1] * (y1 - y0)) / height,
            (x0 + box[2] * (x1 - x0)) / width, (y0 + box[3] * (y1 - y0)) / height]


def source_frames():
    fixed = ROOT / 'reports/20261106_commute/fixed-samples'
    manifest = json.loads((fixed / 'labels.json').read_text(encoding='utf-8'))
    for sample in manifest['samples']:
        rgb = np.asarray(Image.open(fixed / (sample['id'] + '-raw.png')).convert('RGB'))
        assert hashlib.sha256(rgb.tobytes()).hexdigest() == sample['rgbSha256']
        yield manifest['session'], sample['group'], sample['sourceSeconds'], rgb
    folder = ROOT.parent / '20261104_073801'
    for time, group in [(442.5, 'toll_red_light'), (1942.5, 'maintenance'),
                        (2867, 'toll_cones'), (2872.5, 'toll_cones'), (3052.5, 'hood_reflection')]:
        rgb, pts = decode(folder, time)
        yield folder.name, group, pts, rgb



def summarize(frames):
    red = [box for frame in frames if 'red_light' in frame['group'] for box in frame['cones']]
    construction_groups = {'left_construction', 'right_construction', 'maintenance', 'toll_cones'}
    construction = [box for frame in frames if frame['group'] in construction_groups
                    for box in frame['cones']]
    max_red = max((box['score'] for box in red), default=None)
    return dict(
        redCandidates=len(red),
        redFullMatches=sum(box['fullCoverage'] >= .5 for box in red),
        redCropMatches=sum(box['cropCoverage'] >= .5 for box in red),
        maxRedScore=max_red,
        constructionSceneCandidates=len(construction),
        constructionSceneCandidatesAtOrBelowMaxRedScore=(
            sum(box['score'] <= max_red for box in construction) if max_red is not None else None
        ),
        medianFullMs=median(frame['fullMs'] for frame in frames),
        medianCropMs=median(box['cropMs'] for frame in frames for box in frame['cones']),
    )

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    cone_model = MODELS / 'coneslayer-experiment/coneslayer-simplified.onnx'
    light_model = MODELS / 'autoware-detector-experiment/yolox_s_car_ped_tl_detector_960_960_batch_1.onnx'
    cones, lights = ConeDetector(cone_model), LightDetector(light_model)
    frames = []
    for session, group, pts, rgb in source_frames():
        cone_boxes = cones.infer(rgb, CONE_THRESHOLD)
        start = perf_counter()
        full = lights.infer(rgb)
        full_ms = 1000 * (perf_counter() - start)
        observations = []
        for cone in cone_boxes:
            crop, bounds = context_crop(rgb, cone['box'])
            start = perf_counter()
            local = lights.infer(crop)
            crop_ms = 1000 * (perf_counter() - start)
            for item in local:
                item['box'] = remap(item['box'], bounds, rgb.shape)
            observations.append({
                **cone,
                'fullCoverage': max((coverage(cone['box'], item['box']) for item in full), default=0),
                'cropCoverage': max((coverage(cone['box'], item['box']) for item in local), default=0),
                'cropLights': local, 'cropBoundsPx': bounds, 'cropMs': crop_ms,
            })
        frames.append(dict(session=session, group=group, videoPts=pts, fullMs=full_ms,
                           rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                           fullLights=full, cones=observations))
        print(session, group, round(pts, 3), len(cone_boxes),
              sum(x['fullCoverage'] >= .5 for x in observations),
              sum(x['cropCoverage'] >= .5 for x in observations), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = dict(scope='Same-frame image overlap evidence. No detections filtered. Context group labels are not per-box ground truth.',
                  coneThreshold=CONE_THRESHOLD, lightThreshold=LIGHT_THRESHOLD, overlapThreshold=.5, summary=summarize(frames),
                  modelSha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in (cone_model, light_model)}, frames=frames)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
