"""Read-only registered continuous window replay, recomputed from frozen direct evidence."""
import hashlib
import json
from pathlib import Path
from merge_sign_sources import load,merge
from temporal_merged_signs import timeline
from perception import signature
from sign_spatial_context import spatial_context,dual_branch_note
from sign_conditions import records


def present(snapshots):
    result=[]
    for s in snapshots:
        decisions=[dict(d,expiresAt=s['time']+.8,labels=[],value=d['rawIntegerReading'])
                   for d in s['decisions'] if d['rawIntegerReading'] is not None or d['reason'] in ('type_conflict','temporal_ambiguity')]
        result.append(dict(s,decisions=decisions,summary='当前采样有直接联合证据' if s['items'] else '当前采样无联合通过证据，累计中断',
                           expiresAt=s['time']+.8))
    return result


def read(root,session):
    if session!='20261022_073907':return {'schemaVersion':2,'sessionId':session,'snapshots':[],'scope':'No registered temporal evidence for this session'}
    root=Path(root);base=root/'adas-recorder/reports/20261024_sign_conflict'
    frames=json.loads((base/'window/frames.json').read_bytes())
    if frames['sessionId']!=session or frames['sourceSignature']!=signature(root/session):raise ValueError('Recording changed')
    for frame in frames['frames']:
        if hashlib.sha256((base/'window'/frame['image']).read_bytes()).hexdigest()!=frame['imageSha256']:
            raise ValueError('Window image changed')
    rows=merge(load(base/'joint.json',base/'model/results.json')+
               load(base/'model-added/joint.json',base/'model-added/model/results.json'))
    if any(r['sessionId']!=session for r in rows):raise ValueError('Session mismatch')
    snapshots=present(timeline(rows,[f['actualTime'] for f in frames['frames']]))
    dual=root/'adas-recorder/reports/20261025_dual_sign_window'
    dual_frames=json.loads((dual/'scan/frames.json').read_bytes())
    if dual_frames['sessionId']!=session or dual_frames['sourceSignature']!=signature(root/session):
        raise ValueError('Dual-sign recording changed')
    for frame in dual_frames['frames']:
        if hashlib.sha256((dual/'scan'/frame['image']).read_bytes()).hexdigest()!=frame['imageSha256']:
            raise ValueError('Dual-sign window image changed')
    dual_rows=merge(load(dual/'joint.json',dual/'model/results.json'))
    if any(r['sessionId']!=session for r in dual_rows):raise ValueError('Session mismatch')
    dual_snapshots=present(timeline(dual_rows,[f['actualTime'] for f in dual_frames['frames']]))
    condition_path=Path(__file__).with_name('sign_conditions_dual.json')
    conditions=json.loads(condition_path.read_text(encoding='utf-8'))['conditions']
    for snapshot in dual_snapshots:
        current=[r for r in dual_rows if r['time']==snapshot['time']]
        snapshot['spatialContext']=spatial_context(current)
        snapshot['conditionRecords']=records(current,dual_frames['sourceSignature'],conditions)
        snapshot['sceneNote']=dual_branch_note()
    snapshots+=dual_snapshots
    return {'schemaVersion':2,'sessionId':session,'sourceSignature':signature(root/session),
            'conditionRegistrySha256':hashlib.sha256(condition_path.read_bytes()).hexdigest(),
            'registeredWindows':[{'start':f['frames'][0]['actualTime'],'endSampleTime':f['frames'][-1]['actualTime'],'sampleCount':len(f['frames'])} for f in (frames,dual_frames)],
            'snapshots':sorted(snapshots,key=lambda s:s['time']),
            'scope':'Two registered 13-frame windows, no interpolation; evidence lifetime is not speed restriction lifetime'}
