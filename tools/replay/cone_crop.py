"""Optional PC cone crop proposals. Full-frame observations are preserved."""
from time import perf_counter

from experiment_crop import crop_bounds, remap
from refinement import iou

CENTER_LAYOUT = ((.20, .38, .80, .86),)
THRESHOLD = .50
DUPLICATE_IOU = .45
CROP_MARGIN = .015


def retain_crop_box(box, roi):
    """Discard proposals touching a crop-only edge, where boxes can represent fragments."""
    return all(
        edge == frame_edge or abs(value - frame_edge) >= CROP_MARGIN
        for edge, frame_edge, value in zip((0, 0, 1, 1), roi, box)
    )


def supplement(baseline, crop_boxes):
    """Keep every full-frame box. Deduplicate additions in descending score order."""
    added = []
    duplicates = 0
    seen = list(baseline)
    for box in sorted(crop_boxes, key=lambda item: -item['score']):
        if any(iou(box['box'], other['box']) >= DUPLICATE_IOU for other in seen):
            duplicates += 1
            continue
        added.append(box)
        seen.append(box)
    return added, duplicates


def detect(detector, rgb, baseline, layout=CENTER_LAYOUT):
    height, width = rgb.shape[:2]
    began = perf_counter()
    pool = []
    clipped = 0
    for index, roi in enumerate(layout, 1):
        bounds = crop_bounds(roi, width, height)
        x0, y0, x1, y1 = bounds
        margin_reference = tuple(value / scale for value, scale in zip(bounds, (width, height, width, height)))
        for proposal in remap(detector.infer(rgb[y0:y1, x0:x1], THRESHOLD), bounds, width, height):
            if retain_crop_box(proposal['box'], margin_reference):
                pool.append(dict(proposal, tile=index))
            else:
                clipped += 1
    additions, duplicates = supplement(baseline, pool)
    return dict(additions=additions, clipped=clipped, duplicates=duplicates,
                extraMs=(perf_counter() - began) * 1000)
