"""Fixed evaluation set editing with revisions and immutable edit history.

Several independent annotation sets are supported; the original vehicle set keeps
working as the default so existing annotations are never rewritten by accident.
"""
import copy
import hashlib
import json
import threading
from datetime import datetime, timezone

from evaluate_vehicles import box_valid
from perception import signature, write_json

DATASETS = {
    'vehicle-v1': 'adas-recorder/reports/20261018_vehicle_eval',
    'phone-v1': 'adas-recorder/reports/20261104_phone_eval',
}
DEFAULT = 'vehicle-v1'
LOCK = threading.Lock()


def dataset(root, name=DEFAULT):
    if name not in DATASETS:
        raise ValueError('未知标注数据集：' + str(name))
    return root / DATASETS[name]


def read(root, name=DEFAULT):
    with LOCK:
        return json.loads((dataset(root, name) / 'annotations.json').read_text(encoding='utf-8'))


def asset(root, identifier, name=DEFAULT):
    sample = next((s for s in read(root, name)['samples'] if s['id'] == identifier), None)
    if sample is None:
        raise ValueError('Unknown sample')
    path = dataset(root, name) / (sample['id'] + '.png')
    if hashlib.sha256(path.read_bytes()).hexdigest() != sample['imageSha256']:
        raise ValueError('Sample image has changed')
    return path


def save(root, session, payload, name=DEFAULT):
    with LOCK:
        path = dataset(root, name) / 'annotations.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        sample = next((s for s in data['samples'] if s['id'] == payload.get('id') and s['sessionId'] == session), None)
        if sample is None:
            raise ValueError('Unknown sample')
        if type(payload.get('revision')) is not int or payload['revision'] != sample.get('revision', 0):
            raise ValueError('版本冲突，请重新加载后再编辑；当前修改未保存')
        objects = payload.get('objects')
        if not isinstance(objects, list) or len(objects) > 100:
            raise ValueError('目标框数量无效')
        clean = []
        for obj in objects:
            if not isinstance(obj, dict) or obj.get('classId') not in (2, 5, 7) or not box_valid(obj.get('box')):
                raise ValueError('目标类别或坐标无效')
            clean.append({'classId': obj['classId'], 'box': list(obj['box'])})
        confirmed = payload.get('confirmed') is True
        reviewer = payload.get('reviewer', '')
        if not isinstance(reviewer, str) or len(reviewer) > 80 or (confirmed and not reviewer.strip()):
            raise ValueError('确认整帧前请填写复核人')
        notes = payload.get('notes', '')
        if not isinstance(notes, str) or len(notes) > 2000:
            raise ValueError('备注过长')
        if signature(root / session) != sample['sourceSignature']:
            raise ValueError('原始录像发生变化')
        if hashlib.sha256((dataset(root, name) / (sample['id'] + '.png')).read_bytes()).hexdigest() != sample['imageSha256']:
            raise ValueError('样本图片发生变化')
        old = {k: copy.deepcopy(v) for k, v in sample.items() if k != 'history'}
        sample.setdefault('history', []).append(old)
        sample.update(objects=clean, status='confirmed' if confirmed else 'draft', exhaustive=confirmed,
                      reviewer=reviewer.strip(), notes=notes, revision=sample.get('revision', 0) + 1,
                      updatedAt=datetime.now(timezone.utc).isoformat())
        write_json(path, data)
        return sample
