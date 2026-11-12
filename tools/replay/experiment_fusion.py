"""Additive offline vehicle fusion. Original detections are never removed."""
import argparse
import copy
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from diagnose_objects import compare
from perception import write_json
from refinement import VEHICLES, iou

POLICY = {'version': 'full-plus-crop-v1', 'duplicateIou': .45, 'edgeMarginPixels': 4}


def fuse(baseline, crop):
    if baseline.get('experiment') or baseline['status'] != 'complete' or crop['status'] != 'complete':
        raise ValueError('Complete baseline and crop required')
    exp = crop.get('experiment', {})
    if exp.get('kind') != 'crop_only' or crop.get('parentRunId') != baseline['id']:
        raise ValueError('Crop must derive from this baseline')
    if baseline['params'] != crop['params'] or baseline['imageSize'] != crop['imageSize']:
        raise ValueError('Parameters or image size differ')
    compare(baseline, crop, [0, 0, 1, 1])
    width, height = baseline['imageSize']
    left, top, right, bottom = exp['pixelBounds']
    margin = POLICY['edgeMarginPixels']
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError('Invalid crop bounds')
    result = copy.deepcopy(baseline)
    result.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(),
                  parentRunId=baseline['id'], experiment={'kind': 'full_plus_crop',
                  'cropRunId': crop['id'], 'policy': dict(POLICY), 'roi': exp['roi']}, frames=[])
    counts = {'added': 0, 'edge': 0, 'duplicate': 0, 'non_vehicle': 0}
    for full, local in zip(baseline['frames'], crop['frames']):
        frame = copy.deepcopy(full)
        frame['supplementalObjects'], frame['excludedCropObjects'] = [], []
        for obj in sorted(local['objects'], key=lambda o: o['score'], reverse=True):
            a, b, c, d = obj['box']
            reason = None
            if obj['classId'] not in VEHICLES:
                reason = 'non_vehicle'
            elif min(a*width-left, b*height-top, right-c*width, bottom-d*height) <= margin:
                reason = 'edge'
            elif any(p['classId'] in VEHICLES and iou(obj['box'], p['box']) >= POLICY['duplicateIou']
                     for p in frame['objects']):
                reason = 'duplicate'
            if reason:
                frame['excludedCropObjects'].append(dict(copy.deepcopy(obj), exclusionReason=reason))
                counts[reason] += 1
            else:
                added = dict(copy.deepcopy(obj), detectionSource='crop')
                frame['objects'].append(added)
                frame['supplementalObjects'].append(copy.deepcopy(added))
                counts['added'] += 1
        result['frames'].append(frame)
    result.update(objectCount=sum(len(f['objects']) for f in result['frames']),
                  fusionCounts=counts, elapsedSeconds=None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('crop', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = fuse(*[json.loads(p.read_text(encoding='utf-8')) for p in (args.baseline, args.crop)])
    write_json(args.output, result)
    print(json.dumps(result['fusionCounts']))


if __name__ == '__main__':
    main()
