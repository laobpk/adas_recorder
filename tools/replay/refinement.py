"""Conservative, auditable postprocessing; not a new detector or ground truth."""
import copy
import uuid
from datetime import datetime, timezone

import perception

POLICY = {'version': 'review-v1', 'vehicleDuplicateIou': .85,
          'vehicleAmbiguityMargin': .12, 'lightScore': .7,
          'lightNeighborScore': .5, 'lightNeighborIou': .3, 'maxNeighborGap': .45,
          'wideBottomMinWidth': .65, 'wideBottomMinTop': .65, 'wideBottomMinBottom': .95}
VEHICLES = {2, 5, 7}


def iou(a, b):
    intersection = max(0., min(a[2], b[2])-max(a[0], b[0])) * max(0., min(a[3], b[3])-max(a[1], b[1]))
    union = (a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection
    return intersection/union if union > 0 else 0.


def transform(frames):
    policy = POLICY
    output = []
    for index, frame in enumerate(frames):
        raw = copy.deepcopy(frame['objects'])
        kept, candidates = [], []
        for item in sorted(raw, key=lambda o: o['score'], reverse=True):
            obj = copy.deepcopy(item)
            box = obj['box']
            if obj['classId'] in VEHICLES:
                if (box[2]-box[0] >= policy['wideBottomMinWidth'] and box[1] >= policy['wideBottomMinTop']
                        and box[3] >= policy['wideBottomMinBottom']):
                    obj.update(reason='wide_bottom_vehicle', displayLabel='近景宽框待确认')
                    candidates.append(obj)
                    continue
                duplicate = next((other for other in kept if other['classId'] in VEHICLES
                                  and iou(box, other['box']) >= policy['vehicleDuplicateIou']), None)
                if duplicate is not None:
                    if obj['classId'] != duplicate['classId'] and duplicate['score']-obj['score'] <= policy['vehicleAmbiguityMargin']:
                        duplicate['displayLabel'] = '机动车（车型未定）'
                    obj.update(reason='vehicle_duplicate', displayLabel='重叠车型候选')
                    candidates.append(obj)
                    continue
            if obj['classId'] == 9:
                # Past frames only: never interpolate a missing object or bridge a long gap.
                previous = frames[index-1] if index else None
                supported = previous is not None and 0 < frame['time']-previous['time'] <= policy['maxNeighborGap'] and any(
                    p['classId'] == 9 and p['score'] >= policy['lightNeighborScore'] and iou(box, p['box']) >= policy['lightNeighborIou']
                    for p in previous['objects'])
                if obj['score'] < policy['lightScore'] or not supported:
                    obj.update(reason='light_unconfirmed', displayLabel='交通灯待确认')
                    candidates.append(obj)
                    continue
            kept.append(obj)
        output.append(dict(copy.deepcopy(frame), objects=kept, rawObjects=raw, candidates=candidates))
    return output


def create(root, session, payload):
    source = perception.read_result(root, session, payload.get('runId'))
    if source.get('postprocess'):
        raise ValueError('请从原始分析结果生成对照，不能重复叠加过滤')
    if source.get('status') != 'complete':
        raise ValueError('仅支持已完成的分析结果')
    frames = transform(source['frames'])
    record = {key: value for key, value in source.items() if key != 'frames'}
    record.update(id=str(uuid.uuid4()), createdAt=datetime.now(timezone.utc).isoformat(),
                  parentRunId=source['id'], postprocess=POLICY.copy(),
                  rawObjectCount=sum(len(f['rawObjects']) for f in frames),
                  objectCount=sum(len(f['objects']) for f in frames),
                  candidateCount=sum(len(f['candidates']) for f in frames),
                  elapsedSeconds=None, processedFrames=len(frames))
    if perception.signature(root/session) != record['sourceSignature']:
        raise ValueError('原录像已变化，请重新分析')
    folder = perception.output_dir(root, session)
    perception.write_json(folder/(record['id']+'.json'), dict(record, frames=frames))
    perception.write_json(folder/(record['id']+'.meta.json'), record)
    return record
