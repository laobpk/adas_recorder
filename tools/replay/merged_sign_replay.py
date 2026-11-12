"""Single-frame merged evidence replay; source count never means temporal confirmation."""
import json
from pathlib import Path
from merge_sign_sources import load,merge
from perception import signature

SESSIONS={'20261022_073907','20261023_180335'}


def timeline(rows):
    snapshots=[]
    for t in sorted({r['time'] for r in rows}):
        current=[r for r in rows if r['time']==t]
        items=[dict(value=r['value'],count=1,time=t,expiresAt=t+.8,
                    sourceCount=r['sourceCount'],position=i+1) for i,r in enumerate(current) if r['value'] is not None]
        decisions=[dict(value=r['rawIntegerReading'],reason=r['reason'],labels=r['modelLabels'],time=t,
                        expiresAt=t+.8,sourceCount=r['sourceCount'],position=i+1) for i,r in enumerate(current)]
        snapshots.append(dict(time=t,items=items,decisions=decisions))
    return snapshots


def read(root,session):
    if session not in SESSIONS:return {'snapshots':[]}
    root=Path(root);reports=root/'adas-recorder/reports';rows=[]
    for folder in ('20261024_sign_holdout','20261025_sign_independent'):
        base=reports/folder;model_path=base/'model/results.json'
        model=json.loads(model_path.read_bytes())
        for source in model['inputs']:
            cases=json.loads(Path(source['path']).read_bytes())
            if any(c['sessionId']==session for c in cases['cases']) and cases['sourceSignature']!=signature(root/session):
                raise ValueError('Recording changed')
        rows.extend(r for r in load(base/'joint.json',model_path) if r['sessionId']==session)
    return {'snapshots':timeline(merge(rows)),'scope':'Single frame evidence only; sources are not repeated frames'}
