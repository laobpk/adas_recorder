"""Replay a fixed central crop at 5 Hz and export added-box episodes for review."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import av
from PIL import Image, ImageDraw

from cone_crop import CENTER_LAYOUT, THRESHOLD, detect
from build_cone_identity_review import MODEL
from experiment_cones import ConeDetector
from refinement import iou

WINDOWS = [
    ('maintenance', '20261023_073854', 828, 837),
    ('work_truck', '20261103_073507', 2194, 2203),
    ('far_lane', '20261106_073531', 1739, 1748),
    ('junction_posts', '20261020_073333', 2928, 2937),
    ('overpass_reflection', '20261106_073531', 377, 386),
    ('bus_tail_lights', '20261103_073507', 1721, 1730),
    ('barrier_reflection', '20261031_175639', 828, 837),
    ('toll_cones', '20261104_073801', 2865, 2874),
]
HZ = 5
LINK_IOU = .25
LINK_MAX_GAP = .45


def group_additions(rows):
    """Group nearby overlapping boxes into review episodes, without carrying boxes to other frames."""
    episodes = []
    for row in rows:
        moment = row['time']
        candidates = row['additions']
        edges = []
        for index, episode in enumerate(episodes):
            last = episode[-1]
            if not 0 < moment - last['time'] <= LINK_MAX_GAP:
                continue
            for j, item in enumerate(candidates):
                overlap = iou(last['box'], item['box'])
                if overlap >= LINK_IOU:
                    edges.append((overlap, index, j))
        used_episodes, used_boxes = set(), set()
        for _, index, j in sorted(edges, reverse=True):
            if index in used_episodes or j in used_boxes:
                continue
            used_episodes.add(index)
            used_boxes.add(j)
            episodes[index].append(dict(candidates[j], index=row['index'], time=moment))
        for j, item in enumerate(candidates):
            if j not in used_boxes:
                episodes.append([dict(item, index=row['index'], time=moment)])
    return episodes


def mark_crop(img, box, size):
    width, height = img.size
    a, b, c, d = (round(v * scale) for v, scale in zip(box, (width, height, width, height)))
    margin = max(15, round(max(c - a, d - b) * .8))
    x0, y0 = max(0, a - margin), max(0, b - margin)
    crop = img.crop((x0, y0, min(width, c + margin), min(height, d + margin)))
    ImageDraw.Draw(crop).rectangle((a - x0, b - y0, c - x0, d - y0), outline='#ffe057')
    scale = min(size[0] / crop.width, size[1] / crop.height)
    return crop.resize((round(crop.width * scale), round(crop.height * scale)))


def sheet(output, name, episodes, images):
    for offset in range(0, len(episodes), 12):
        entries = episodes[offset:offset + 12]
        image = Image.new('RGB', (1200, 120 * len(entries)), '#142434')
        draw = ImageDraw.Draw(image)
        for i, entry in enumerate(entries):
            top = i * 120
            members = entry['members']
            draw.text((8, top + 6), f"{entry['id']}    {len(members)} obs.    {members[0]['time']:.2f}–{members[-1]['time']:.2f}s", fill='white')
            selected = [members[i] for i in sorted(set((0, len(members)//2, len(members)-1)))]
            representative = selected[len(selected)//2]
            frame = images[representative['index']].copy()
            width, height = frame.size
            box = [round(v * s) for v, s in zip(representative['box'], (width, height, width, height))]
            ImageDraw.Draw(frame).rectangle(box, outline='#ffe057', width=3)
            image.paste(frame.resize((170, 96)), (6, top + 22))
            for k, target in enumerate(selected):
                img = images[target['index']]
                crop = mark_crop(img, target['box'], (328, 90))
                x = 185 + 338 * k
                image.paste(crop, (x, top + 24))
                draw.text((x + crop.width + 3, top + 24), f"{target['time']:.2f}", fill='white')
        image.save(output / f'{name}-review-{offset // 12 + 1}.jpg', quality=93)


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered)-1, int(fraction * len(ordered)))]


def evaluate_window(detector, source, name, start, end, output):
    rows, images = [], {}
    with av.open(str(source / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(start / float(stream.time_base)), backward=True, stream=stream)
        target = start
        decode_started = perf_counter()
        for frame in container.decode(stream):
            moment = float(frame.pts * stream.time_base)
            if moment < target:
                continue
            if target >= end:
                break
            rgb = frame.to_ndarray(format='rgb24')
            decode_ms = (perf_counter() - decode_started) * 1000
            if moment - target > .18:
                raise ValueError(f'{name} missed sample at {target}: {moment}')
            compute_started = perf_counter()
            baseline = detector.infer(rgb, THRESHOLD)
            full_ms = (perf_counter() - compute_started) * 1000
            result = detect(detector, rgb, baseline, CENTER_LAYOUT)
            full_crop_ms = (perf_counter() - compute_started) * 1000
            index = len(rows)
            if result['additions']:
                images[index] = Image.fromarray(rgb)
            rows.append(dict(index=index, target=target, time=moment, fullMs=full_ms,
                             extraMs=result['extraMs'], decodeAndConeMs=decode_ms + full_crop_ms,
                             baseline=baseline, additions=result['additions'],
                             duplicateCount=result['duplicates'], clippedCount=result['clipped']))
            target = start + len(rows) / HZ
            decode_started = perf_counter()
    expected = round((end - start) * HZ)
    if len(rows) != expected:
        raise ValueError(f'{name} has {len(rows)}/{expected} samples')
    episodes = [dict(id=f'e{i:02d}', members=members) for i,members in enumerate(group_additions(rows), 1)]
    sheet(output, name, episodes, images)
    return dict(name=name, session=source.name, start=start, end=end, frames=rows, episodes=episodes,
                baselineBoxCount=sum(len(row['baseline']) for row in rows),
                additionalBoxCount=sum(len(row['additions']) for row in rows),
                framesWithAdditions=sum(bool(row['additions']) for row in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    detector = ConeDetector(MODEL)
    # Warm the same execution path before measuring.
    import numpy as np
    detector.infer(np.zeros((720,1280,3), dtype=np.uint8), THRESHOLD)
    windows = []
    for name, session, start, end in WINDOWS:
        window = evaluate_window(detector, args.root / session, name, start, end, args.output)
        windows.append(window)
        print(name, len(window['frames']), window['additionalBoxCount'], len(window['episodes']), flush=True)
    frames = [row for window in windows for row in window['frames']]
    report = dict(
        scope='Fixed selected windows. Episodes group nearby added boxes for review; they do not establish identity or ground truth.',
        modelSha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(), threshold=THRESHOLD,
        layout=CENTER_LAYOUT, sampleHz=HZ, linkIoU=LINK_IOU, maxLinkGap=LINK_MAX_GAP,
        frames=len(frames), windowSeconds=sum(w['end']-w['start'] for w in windows),
        costs={k: dict(median=median(r[k] for r in frames),
                       p95=percentile([r[k] for r in frames],.95))
               for k in ('fullMs','extraMs','decodeAndConeMs')}, windows=windows)
    (args.output / 'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
