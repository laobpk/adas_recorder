"""Manual acceptance of the near-field corridor, judged per side.

A single verdict per frame was too coarse: the left boundary can be right while the
right one is wrong. Each side is stored separately, either "ok"/"unsure" or "drawn"
with the two points the reviewer clicked on the image (top guide row and bottom guide
row). The drawn points are the human boundary, so the estimator error can be measured
in pixels instead of guessed.
"""
import json
import threading
from datetime import datetime, timezone

from perception import write_json

SIDES = ('left', 'right')
VERDICTS = ('ok', 'drawn', 'unsure')
GUIDES = (0.62, 0.80)
RUNS = {
    'corridor-v2': {
        'folder': 'adas-recorder/reports/20261104_phone_eval/corridor-v2',
        'result': 'corridor-v2.json',
        'images': 'adas-recorder/reports/20261104_phone_eval',
        'file': 'lane-check.json',
    },
}
LOCK = threading.Lock()
NEAR_PX = 40


def run_config(root, run):
    if run not in RUNS:
        raise ValueError('未知走廊结果：' + str(run))
    config = RUNS[run]
    folder = root / config['folder']
    return {'folder': folder,
            'result': folder / config['result'],
            'images': root / config['images'],
            'file': folder / config['file']}


def legacy(value):
    """Convert a 5-way frame verdict from the first page version into two sides."""
    both_ok = value == 'correct'
    return {side: {'verdict': 'ok' if both_ok else 'unsure'} for side in SIDES}


def read(root, run):
    config = run_config(root, run)
    result = json.loads(config['result'].read_text(encoding='utf-8'))
    annotations = json.loads((config['images'] / 'annotations.json').read_text(encoding='utf-8'))
    samples = {sample['id']: sample for sample in annotations['samples']}
    path = config['file']
    stored = json.loads(path.read_text(encoding='utf-8')).get('frames', {}) if path.is_file() else {}
    frames = []
    for entry in result['samples']:
        if not entry.get('accepted'):
            continue
        sample = samples[entry['sample']]
        vehicles = [{'box': obj['box'], 'classId': obj['classId']} for obj in sample['objects']
                    if (obj['box'][3] - obj['box'][1]) * 720 >= NEAR_PX]
        record = stored.get(entry['sample'], {})
        if 'verdict' in record:
            record = legacy(record['verdict'])
        frames.append({'id': entry['sample'], 'lines': entry['lines'], 'support': entry.get('support'),
                       'vehicles': vehicles,
                       'left': record.get('left'), 'right': record.get('right'),
                       'laneChange': bool(record.get('laneChange')),
                       'updatedAt': record.get('updatedAt')})
    judged = sum(1 for frame in frames if frame['laneChange'] or (frame['left'] and frame['right']))
    return {'run': run, 'imageSize': [1280, 720], 'nearPixels': NEAR_PX, 'guides': GUIDES,
            'frames': frames, 'judged': judged}


def asset(root, run, identifier):
    config = run_config(root, run)
    if not isinstance(identifier, str) or not identifier or any(c in identifier for c in ('/', '\\', ':')) or identifier in ('.', '..'):
        raise ValueError('Invalid frame identifier')
    samples = json.loads((config['images'] / 'annotations.json').read_text(encoding='utf-8'))['samples']
    if identifier not in {sample['id'] for sample in samples}:
        raise ValueError('Unknown frame')
    path = (config['images'] / (identifier + '.png')).resolve()
    if not path.is_relative_to(config['images'].resolve()):
        raise ValueError('Frame outside image directory')
    if not path.is_file():
        raise ValueError('Unknown frame')
    return path


def clean_side(side, value):
    if not isinstance(value, dict):
        raise ValueError('缺少单侧判读')
    verdict = value.get('verdict')
    if verdict not in VERDICTS:
        raise ValueError('未知单侧判读')
    out = {'verdict': verdict}
    if verdict == 'drawn':
        points = value.get('points')
        if (not isinstance(points, list) or len(points) != 2 or
                any(not isinstance(p, list) or len(p) != 2 for p in points)):
            raise ValueError('画线需要两个点')
        clean = []
        for x, y in points:
            if type(x) not in (int, float) or type(y) not in (int, float):
                raise ValueError('坐标无效')
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError('坐标越界')
            clean.append([round(float(x), 5), round(float(y), 5)])
        if abs(clean[0][1] - clean[1][1]) < 0.03:
            raise ValueError('两个点太近，请分别点在上、下两条参考线上')
        if clean[0][1] > clean[1][1]:
            clean.reverse()
        out['points'] = clean
    return out


def save(root, run, payload):
    with LOCK:
        config = run_config(root, run)
        identifier = payload.get('id')
        if not isinstance(identifier, str) or not identifier:
            raise ValueError('缺少样本编号')
        if identifier not in {entry['sample'] for entry in
                              json.loads(config['result'].read_text(encoding='utf-8'))['samples']
                              if entry.get('accepted')}:
            raise ValueError('该帧不在当前走廊结果中')
        left = clean_side('left', payload.get('left') or ({'verdict': 'unsure'} if payload.get('laneChange') else None))
        right = clean_side('right', payload.get('right') or ({'verdict': 'unsure'} if payload.get('laneChange') else None))
        note = payload.get('note', '')
        if not isinstance(note, str) or len(note) > 500:
            raise ValueError('备注过长')
        path = config['file']
        data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'run': run, 'frames': {}}
        data.setdefault('frames', {})[identifier] = {
            'left': left, 'right': right, 'laneChange': payload.get('laneChange') is True, 'note': note,
            'updatedAt': datetime.now(timezone.utc).isoformat(),
        }
        write_json(path, data)
        judged = sum(1 for value in data['frames'].values()
                     if value.get('laneChange') or (value.get('left') and value.get('right')))
        return {'id': identifier, 'left': left, 'right': right, 'judged': judged}
