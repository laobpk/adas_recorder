"""Offline candidate crop experiment. Fit rules only with the development split."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from verify_cone_identity_review import evaluate

FEATURE_VERSION = 1
FEATURES = ('stripeContrast', 'neutralRowSupport')
MIN_WIDTH = 8
MIN_HEIGHT = 12


def texture(rgb, bounds):
    height, width = rgb.shape[:2]
    x0, y0, x1, y1 = (round(value * axis) for value, axis in zip(
        bounds, (width, height, width, height)))
    if x1 - x0 < MIN_WIDTH or y1 - y0 < MIN_HEIGHT:
        return None
    # Sample the central half at native resolution, avoiding most side background.
    inset = (x1 - x0) // 4
    crop = rgb[y0:y1, x0 + inset:x1 - inset].astype(np.float32)
    red = crop[:, :, 0] - np.maximum(crop[:, :, 1], crop[:, :, 2])
    row_red = np.median(red, axis=1)
    band = max(2, round(len(row_red) / 12))
    smoothed = np.convolve(row_red, np.ones(band) / band, mode='valid')
    stripe_contrast = 0.0
    for i in range(band, len(smoothed) - band):
        before = smoothed[:i - band + 1].max()
        after = smoothed[i + band:].max()
        stripe_contrast = max(stripe_contrast, min(before, after) - smoothed[i])
    # A contrasting band should be locally less saturated and not just a dark gap.
    luminance = crop @ np.array([.2126, .7152, .0722], dtype=np.float32)
    bright_neutral = (np.ptp(crop, axis=2) <= 36) & (luminance >= np.median(luminance))
    neutral_row_support = np.quantile(bright_neutral.mean(axis=1), .75)
    return {
        'stripeContrast': round(float(stripe_contrast), 4),
        'neutralRowSupport': round(float(neutral_row_support), 4),
    }


def fit_rule(observations, field):
    development = [r for r in observations if r['split'] == 'development' and r['features'] is not None]
    cones = [r['features'][field] for r in development if r['label'] == 'cone']
    if not cones:
        raise ValueError('No development cones with measurable features')
    return min(cones)


def summarize(observations, field, threshold):
    groups = defaultdict(lambda: {'all': Counter(), 'flagged': Counter(), 'too_small': Counter()})
    for row in observations:
        group = groups[row['split']]
        group['all'][row['label']] += 1
        if row['features'] is None:
            group['too_small'][row['label']] += 1
        elif row['features'][field] < threshold:
            group['flagged'][row['label']] += 1
    return dict(groups)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--rules-from', type=Path, help='Use the thresholds from a frozen experiment without refitting')
    args = parser.parse_args()
    manifest = json.loads((args.folder / 'manifest.json').read_text(encoding='utf-8'))
    snapshot = evaluate(args.folder, manifest['threshold'])
    labels = json.loads((args.folder / 'labels.json').read_text(encoding='utf-8'))
    observations = []
    for frame in manifest['frames']:
        with Image.open(args.folder / (frame['id'] + '.png')) as image:
            rgb = np.asarray(image.convert('RGB'))
        for candidate in frame['candidates']:
            start = perf_counter()
            features = texture(rgb, candidate['box'])
            elapsed = (perf_counter() - start) * 1000
            observations.append(dict(
                id=candidate['id'], split=frame['split'], site=labels['siteGroups'][frame['id']],
                label=labels['candidates'][candidate['id']]['class'], score=candidate['score'],
                features=features, featureMs=elapsed))
    frozen = None
    if args.rules_from:
        frozen = json.loads(args.rules_from.read_text(encoding='utf-8'))
        if frozen['featureVersion'] != FEATURE_VERSION or frozen['source']['modelSha256'] != snapshot['modelSha256']:
            raise ValueError('Frozen thresholds use a different feature or detector version')
    rules = {}
    for field in FEATURES:
        threshold = frozen['rules'][field]['minimum'] if frozen else fit_rule(observations, field)
        rules[field] = dict(minimum=threshold, results=summarize(observations, field, threshold))
    result = dict(scope='Review only. A flag indicates weak crop evidence, not object identity. Small boxes remain unknown.',
                  featureVersion=FEATURE_VERSION, source=snapshot, rules=rules, candidates=observations,
                  thresholdSource=args.rules_from.name if args.rules_from else 'development')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(rules, indent=2))


if __name__ == '__main__':
    main()
