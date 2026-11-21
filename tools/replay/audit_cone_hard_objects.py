"""Compare the cone detector and frozen crop filter on selected visible object boxes."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from audit_cone_crop_texture import FEATURES, FEATURE_VERSION, texture
from build_cone_identity_review import MODEL, THRESHOLD
from experiment_cones import ConeDetector
from refinement import iou


def one_to_one(truth, predictions, threshold):
    """Maximize match count, with deterministic IoU ordering for alternatives."""
    neighbors = []
    for obj in truth:
        overlaps = [(iou(obj['box'], p['box']), i) for i, p in enumerate(predictions)]
        neighbors.append([i for score, i in sorted(overlaps, reverse=True) if score >= threshold])
    owners = {}

    def assign(j, visited):
        for i in neighbors[j]:
            if i in visited:
                continue
            visited.add(i)
            if i not in owners or assign(owners[i], visited):
                owners[i] = j
                return True
        return False

    for j in range(len(truth)):
        assign(j, set())
    return {truth[j]['id']: predictions[i]['id'] for i, j in owners.items()}


def inspect_frame(folder, frame, annotations, detector, minima):
    with Image.open(folder / (frame['id'] + '.png')) as image:
        rgb = np.asarray(image.convert('RGB'))
    if hashlib.sha256(rgb.tobytes()).hexdigest() != frame['rgbSha256']:
        raise ValueError(f"Frame hash mismatch: {frame['id']}")
    height, width = rgb.shape[:2]
    if [width, height] != frame['size']:
        raise ValueError('Frame dimensions mismatch')
    roi = frame['roiPx']
    truth = []
    for obj in annotations:
        a, b, c, d = obj['visibleBoxPx']
        if not (0 <= roi[0] <= a < c <= roi[2] <= width and 0 <= roi[1] <= b < d <= roi[3] <= height):
            raise ValueError(f"Target outside review crop: {obj['id']}")
        truth.append(dict(obj, box=[a / width, b / height, c / width, d / height]))
    proposals = []
    for index, proposal in enumerate(detector.infer(rgb, THRESHOLD), 1):
        measures = texture(rgb, proposal['box'])
        flags = [field for field in minima if measures is not None and measures[field] < minima[field]]
        proposals.append(dict(proposal, id=index, weakEvidence=flags, features=measures))
    approaches = {'baseline': proposals}
    approaches.update({field: [p for p in proposals if field not in p['weakEvidence']] for field in minima})
    matches = {str(level): {name: one_to_one(truth, predictions, level)
                            for name, predictions in approaches.items()} for level in (.3, .5)}
    draw_review(folder, frame, rgb, truth, matches['0.3'], proposals)
    return dict(frame, annotations=truth, proposals=proposals, matches=matches)


def draw_review(folder, frame, rgb, truth, matches, proposals):
    image = Image.fromarray(rgb)
    width, height = image.size
    draw = ImageDraw.Draw(image)
    by_id = {p['id']: p for p in proposals}
    for obj in truth:
        match = matches['baseline'].get(obj['id'])
        removed = [field for field in FEATURES if match and obj['id'] not in matches[field]]
        color = '#ff6b6b' if match is None else '#ffcb46' if removed else '#66ffcc'
        draw.rectangle(obj['visibleBoxPx'], outline=color, width=2)
        mark = 'miss' if match is None else 'lost ' + '/'.join(str(FEATURES.index(f) + 1) for f in removed) if removed else 'retained'
        x, y = obj['visibleBoxPx'][:2]
        draw.text((x, max(0, y - 12)), mark, fill=color, stroke_width=1, stroke_fill='black')
        if match:
            prediction = by_id[match]
            draw.rectangle(tuple(round(p * scale) for p, scale in zip(
                prediction['box'], (width, height, width, height))), outline='#b8a9ff')
    image.save(folder / (frame['id'] + '-result.jpg'), quality=94)


def summary(frames, level):
    total = Counter(obj['class'] for f in frames for obj in f['annotations'])
    counts = {}
    for approach in ('baseline', *FEATURES):
        counts[approach] = Counter(
            obj['class'] for frame in frames for obj in frame['annotations']
            if obj['id'] in frame['matches'][level][approach]
        )
    return {'annotated': total, 'matched': counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--rules-from', required=True, type=Path)
    args = parser.parse_args()
    snapshot = json.loads((args.folder / 'frames.json').read_text(encoding='utf-8'))
    truth = json.loads((args.folder / 'truth.json').read_text(encoding='utf-8'))['frames']
    rules = json.loads(args.rules_from.read_text(encoding='utf-8'))
    model_hash = hashlib.sha256(MODEL.read_bytes()).hexdigest()
    if rules['featureVersion'] != FEATURE_VERSION or rules['source']['modelSha256'] != model_hash:
        raise ValueError('Frozen rules use a different detector or feature version')
    minima = {field: rules['rules'][field]['minimum'] for field in FEATURES}
    if len(snapshot) != len(truth) or {f['id'] for f in snapshot} != truth.keys():
        raise ValueError('Frame and target annotation IDs differ')
    detector = ConeDetector(MODEL)
    frames = [inspect_frame(args.folder, frame, truth[frame['id']], detector, minima) for frame in snapshot]
    results = {level: summary(frames, level) for level in ('0.3', '0.5')}
    payload = dict(scope='Selected visible boxes only. Crop filtering is counterfactual.',
                   modelSha256=model_hash, candidateThreshold=THRESHOLD, minimums=minima,
                   summary=results, frames=frames)
    (args.folder / 'results.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
