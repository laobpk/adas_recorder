"""Human review notes and source-frame evidence, separate from model predictions."""
import hashlib
import io
import json
import math
import threading
from datetime import datetime, timezone

import perception

LOCK = threading.Lock()
KINDS = {'missed_object', 'false_object', 'wrong_lane', 'blur', 'other'}
STATES = {'open', 'confirmed', 'dismissed'}


def directory(root, session):
    return root / '.adas-analysis' / 'reviews' / session


def fields(payload):
    kinds, notes = payload.get('kinds'), payload.get('notes', '')
    if not isinstance(kinds, list) or not kinds or any(not isinstance(k, str) or k not in KINDS for k in kinds):
        raise ValueError('至少选择一个有效问题类型')
    if not isinstance(notes, str) or len(notes) > 2000:
        raise ValueError('备注最多2000字')
    state = payload.get('state', 'open')
    if not isinstance(state, str) or state not in STATES:
        raise ValueError('复核状态无效')
    return {'kinds': sorted(set(kinds)), 'notes': notes.strip(), 'state': state}


def listing(root, session):
    folder = directory(root, session)
    current = perception.signature(root/session) if (root/session/'camera.mp4').is_file() else None
    records = []
    for path in folder.glob('*.json'):
        record = json.loads(path.read_text(encoding='utf-8'))
        record['sourceChanged'] = record['sourceSignature'] != current
        records.append(record)
    return sorted(records, key=lambda r: (r['frameTime'], r['createdAt']))


def extract(folder, requested):
    import av
    with av.open(str(folder/'camera.mp4')) as container:
        stream = container.streams.video[0]
        zero = float((stream.start_time or 0)*stream.time_base)
        duration = float(stream.duration*stream.time_base) if stream.duration else float(container.duration/av.time_base)
        if requested > duration:
            raise ValueError('所选时刻超出视频长度')
        container.seek(int((min(requested, max(0, duration-.001))+zero)/stream.time_base), stream=stream, backward=True)
        chosen = None
        for frame in container.decode(video=0):
            if frame.pts is None:
                continue
            timestamp = float(frame.pts*frame.time_base)-zero
            if timestamp > requested + .000001:
                if chosen is None:
                    chosen = (timestamp, frame)
                break
            chosen = (timestamp, frame)
        if chosen is None:
            raise ValueError('无法提取此时刻的视频帧')
        timestamp, frame = chosen
        buffer = io.BytesIO()
        frame.to_image().save(buffer, format='PNG')
        return timestamp, [frame.width, frame.height], buffer.getvalue()


def prediction(root, session, run_id, timestamp):
    if run_id is None or run_id == '':
        return None
    result = perception.read_result(root, session, run_id)
    params = result['params']
    nearest = min(result['frames'], key=lambda f: abs(f['time']-timestamp), default=None)
    matched = (nearest and params['start'] <= timestamp < params['start']+params['seconds']
               and abs(nearest['time']-timestamp) <= min(.3, .5/params['fps']+.04))
    return {'runId': run_id, 'model': result['model'], 'modelSha256': result['modelSha256'],
            'postprocess': result.get('postprocess'),
            'params': params, 'frame': nearest if matched else None,
            'deltaSeconds': nearest['time']-timestamp if matched else None}


def save(root, session, payload):
    identifier = payload.get('id')
    if not perception.is_uuid(identifier):
        raise ValueError('无效记录ID')
    values = fields(payload)
    action = payload.get('action', 'create')
    if action not in ('create', 'update'):
        raise ValueError('无效操作')
    path = directory(root, session)/(identifier+'.json')
    with LOCK:
        now = datetime.now(timezone.utc).isoformat()
        if action == 'update':
            if not path.is_file():
                raise ValueError('复核记录不存在')
            record = json.loads(path.read_text(encoding='utf-8'))
            if type(payload.get('revision')) is not int or payload['revision'] != record['revision']:
                raise ValueError('记录已被修改，请刷新列表后再保存')
            record['history'].append({key: record[key] for key in ('revision','updatedAt','kinds','notes','state')})
            record.update(values, revision=record['revision']+1, updatedAt=now)
        else:
            requested = payload.get('time')
            if type(requested) not in (int, float) or not math.isfinite(requested) or not 0 <= requested <= 86400:
                raise ValueError('视频时刻无效')
            source = perception.signature(root/session)
            view = payload.get('predictionView', 'raw')
            show_candidates = payload.get('showCandidates', True)
            if view not in ('raw', 'refined') or type(show_candidates) is not bool:
                raise ValueError('无效预测显示配置')
            request = dict(values, time=requested, runId=payload.get('runId'),
                           predictionView=view, showCandidates=show_candidates)
            if path.is_file():
                record = json.loads(path.read_text(encoding='utf-8'))
                if record['request'] != request or record['sourceSignature'] != source:
                    raise ValueError('记录ID冲突，请重新标记')
                return record
            if len(list(path.parent.glob('*.json'))) >= 1000:
                raise ValueError('每个会话最多1000条复核记录')
            timestamp, size, png = extract(root/session, requested)
            evidence = prediction(root, session, payload.get('runId'), timestamp)
            if source != perception.signature(root/session):
                raise ValueError('提取期间录像发生变化，请重新标记')
            record = dict(values, id=identifier, sessionId=session, revision=1,
                          createdAt=now, updatedAt=now, requestedTime=requested, frameTime=timestamp,
                          imageSize=size, imageSha256=hashlib.sha256(png).hexdigest(),
                          sourceSignature=source, prediction=evidence, request=request, history=[])
            record.update(predictionView=view, showCandidates=show_candidates)
            path.parent.mkdir(parents=True, exist_ok=True)
            image = path.with_suffix('.png')
            temporary = image.with_suffix('.png.tmp')
            try:
                temporary.write_bytes(png)
                temporary.replace(image)
            finally:
                temporary.unlink(missing_ok=True)
        perception.write_json(path, record)
    return record
