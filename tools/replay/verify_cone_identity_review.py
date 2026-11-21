"""Validate a frozen candidate review pack and count retained labels at a score cutoff."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

from PIL import Image


def evaluate(folder, cutoff):
    if not math.isfinite(cutoff) or not 0 <= cutoff <= 1:
        raise ValueError('Score cutoff must be within [0, 1]')
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    labels = json.loads((folder / 'labels.json').read_text(encoding='utf-8'))
    if cutoff < manifest['threshold']:
        raise ValueError('Cutoff is below the frozen detector threshold')
    classes = set(manifest['classes'])
    frame_ids, candidate_ids = set(), set()
    site_splits, by_split = {}, defaultdict(lambda: {'frames': 0, 'all': Counter(), 'retained': Counter()})
    for frame in manifest['frames']:
        fid, split = frame['id'], frame['split']
        if fid in frame_ids:
            raise ValueError(f'Duplicate frame {fid}')
        frame_ids.add(fid)
        site = labels['siteGroups'][fid]
        if site_splits.setdefault(site, split) != split:
            raise ValueError(f'Site {site} appears in multiple splits')
        with Image.open(folder / f'{fid}.png') as raw:
            digest = hashlib.sha256(raw.convert('RGB').tobytes()).hexdigest()
        if digest != frame['rgbSha256']:
            raise ValueError(f'Frame hash mismatch: {fid}')
        with Image.open(folder / f'{fid}-review.jpg') as review:
            review.verify()
        counts = by_split[split]
        counts['frames'] += 1
        for row in frame['candidates']:
            cid = row['id']
            if cid in candidate_ids:
                raise ValueError(f'Duplicate candidate {cid}')
            candidate_ids.add(cid)
            cls = labels['candidates'][cid]['class']
            if cls not in classes:
                raise ValueError(f'Unknown class for {cid}: {cls}')
            x0, y0, x1, y1 = row['box']
            if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1 and
                    manifest['threshold'] <= row['score'] <= 1):
                raise ValueError(f'Invalid box or score: {cid}')
            counts['all'][cls] += 1
            if row['score'] >= cutoff:
                counts['retained'][cls] += 1
    if candidate_ids != labels['candidates'].keys() or frame_ids != labels['siteGroups'].keys():
        raise ValueError('Manifest and annotation keys differ')
    return {
        'scope': 'Retention of already-detected, individually reviewed boxes. No exhaustive recall or precision.',
        'frames': len(frame_ids), 'candidates': len(candidate_ids), 'sites': len(site_splits),
        'modelSha256': manifest['modelSha256'], 'cutoff': cutoff, 'splits': dict(by_split),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--cutoff', type=float, default=.5)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = json.dumps(evaluate(args.folder, args.cutoff), indent=2)
    if args.output:
        args.output.write_text(result + '\n', encoding='utf-8')
    print(result)


if __name__ == '__main__':
    main()
