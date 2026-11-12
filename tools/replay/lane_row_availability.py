"""How often is a boundary pair available at fixed rows? (lane evidence baseline)

Used to decide whether an ego-lane corridor could be anchored at a near row and
tracked, instead of requiring a pair exactly at each vehicle contact row.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

import lane_relation
from perception import Engine, lane_polygons, letterbox

ROWS = [.55, .60, .65, .70, .75, .80, .85]
PARAMS = {'roiTop': .35, 'roiBottom': .88}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.dataset.read_text(encoding='utf-8'))
    engine = Engine()
    tally = {row: 0 for row in ROWS}
    frames = 0
    for sample in data['samples']:
        if sample['status'] != 'confirmed':
            continue
        image = Image.open(args.dataset.parent / (sample['id'] + '.png')).convert('RGB')
        rgb = np.asarray(image)
        lane_input, transform = letterbox(rgb, True)
        lane_input = ((lane_input / 255 - np.array([.485, .456, .406], dtype=np.float32)) /
                      np.array([.229, .224, .225], dtype=np.float32))
        result = engine.lanes.run(['lane_line_seg'], {engine.lanes.get_inputs()[0].name: lane_input.transpose(2, 0, 1)[None]})[0]
        polygons, _ = lane_polygons(result, transform, PARAMS['roiTop'], PARAMS['roiBottom'])
        frames += 1
        for row in ROWS:
            if lane_relation.boundary_pair(polygons, row):
                tally[row] += 1
    summary = {'frames': frames, 'pairAvailable': {str(row): tally[row] for row in ROWS},
               'coverage': {str(row): round(tally[row] / frames, 3) for row in ROWS}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=1), encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
