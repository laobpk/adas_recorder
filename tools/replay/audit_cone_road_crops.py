"""Offline comparison of fixed road crops using the same cone detector."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from PIL import Image

from audit_cone_hard_objects import one_to_one
from build_cone_identity_review import MODEL, draw_review
from cone_crop import CENTER_LAYOUT, CROP_MARGIN, DUPLICATE_IOU, THRESHOLD, detect
from experiment_cones import ConeDetector
from refinement import iou

LAYOUTS = {
    'center': CENTER_LAYOUT,
    'two_tiles': ((0, .38, .58, .86), (.42, .38, 1, .86)),
}
MATCH_IOU = .30
PHYSICAL = {'cone', 'delineator'}


def freeze_rgb(folder, frame):
    with Image.open(folder / (frame['id'] + '.png')) as image:
        rgb = np.asarray(image.convert('RGB'))
    if hashlib.sha256(rgb.tobytes()).hexdigest() != frame['rgbSha256']:
        raise ValueError(f'Frame changed: {folder.name}/{frame["id"]}')
    return rgb


def identified_additions(additions, labels):
    found = []
    for obj in additions:
        best = max(labels, default=None, key=lambda label: iou(obj['box'], label['box']))
        category = best['class'] if best and iou(obj['box'], best['box']) >= MATCH_IOU else 'unlabelled'
        found.append(dict(obj, matchedKnownClass=category))
    return found


def build_records(folder, truth=None):
    if truth is not None:
        frames = json.loads((folder / 'frames.json').read_text(encoding='utf-8'))
        labels = json.loads(truth.read_text(encoding='utf-8'))['frames']
    else:
        frames = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))['frames']
        labels = json.loads((folder / 'labels.json').read_text(encoding='utf-8'))['candidates']
    for frame in frames:
        rgb = freeze_rgb(folder, frame)
        height, width = rgb.shape[:2]
        if truth is not None:
            targets = [dict(obj, box=[v / scale for v, scale in zip(
                obj['visibleBoxPx'], (width, height, width, height))]) for obj in labels[frame['id']]]
        else:
            targets = [dict(obj, **labels[obj['id']]) for obj in frame['candidates']]
        yield frame, rgb, targets


def evaluate_frame(detector, frame, rgb, labels, suite, output):
    start = perf_counter()
    baseline = [dict(obj, id=f'b{i}') for i, obj in enumerate(detector.infer(rgb, THRESHOLD), 1)]
    baseline_ms = (perf_counter() - start) * 1000
    physical = [obj for obj in labels if obj['class'] in PHYSICAL]
    before = one_to_one(physical, baseline, MATCH_IOU)
    checks = {}
    for name, layout in LAYOUTS.items():
        result = detect(detector, rgb, baseline, layout)
        additions = [dict(obj, id=f'a{i}') for i, obj in enumerate(result['additions'], 1)]
        result['additions'] = identified_additions(additions, labels)
        matched = one_to_one(physical, baseline + additions, MATCH_IOU)
        result['gains'] = {obj['id']: obj['class'] for obj in physical
                           if obj['id'] in matched and obj['id'] not in before}
        result['losses'] = {obj['id']: obj['class'] for obj in physical
                            if obj['id'] in before and obj['id'] not in matched}
        result['matchedPhysicalCount'] = len(matched)
        checks[name] = result
        if additions:
            frame_id = f'{suite}-{frame["id"]}-{name}'
            draw_review(Image.fromarray(rgb), frame_id, 'additional proposals', additions).save(
                output / (frame_id + '.jpg'), quality=92)
    return dict(id=frame['id'], source=frame['session'], pts=frame.get('pts', frame.get('videoPts')),
                suite=suite, baselineCount=len(baseline), baselineMs=baseline_ms,
                baselinePhysicalMatches=len(before), availablePhysicalLabels=len(physical), layouts=checks)


def summarize(rows, name):
    runs = [r['layouts'][name] for r in rows]
    return dict(
        extraMsMedian=median(run['extraMs'] for run in runs),
        additions=sum(len(run['additions']) for run in runs),
        duplicates=sum(run['duplicates'] for run in runs),
        clipped=sum(run['clipped'] for run in runs),
        additionsByKnownClass=Counter(obj['matchedKnownClass'] for run in runs for obj in run['additions']),
        recovered=Counter(label for run in runs for label in run['gains'].values()),
        lost=Counter(label for run in runs for label in run['losses'].values()),
        matchedPhysicalTotal=sum(run['matchedPhysicalCount'] for run in runs),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review_root', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    detector = ConeDetector(MODEL)
    suites = [('hard_objects', args.review_root / 'hard-objects', args.review_root / 'hard-objects/truth.json'),
              ('identity', args.review_root, None),
              ('additional', args.review_root / 'additional-probe', None)]
    rows = []
    for suite, folder, truth in suites:
        for frame, rgb, labels in build_records(folder, truth):
            rows.append(evaluate_frame(detector, frame, rgb, labels, suite, args.output))
    report = dict(
        scope='Offline fixed-layout comparison. Labels only cover selected objects. Unmatched additions require visual review.',
        modelSha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(), detectorThreshold=THRESHOLD,
        matchIoU=MATCH_IOU, duplicateIoU=DUPLICATE_IOU, cropMargin=CROP_MARGIN, normalizedLayouts=LAYOUTS,
        baselineMsMedian=median(r['baselineMs'] for r in rows),
        suites={suite: {name: summarize([r for r in rows if r['suite'] == suite], name)
                         for name in LAYOUTS} for suite, _, _ in suites},
        frames=rows)
    (args.output / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report['suites'], indent=2))


if __name__ == '__main__':
    main()
