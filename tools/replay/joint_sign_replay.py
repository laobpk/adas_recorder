"""Read-only replay of causal joint evidence, with overlapping source frames deduplicated."""
import hashlib
import json
from pathlib import Path
from joint_sign_evidence import aligned
from sign_replay import SESSION,timeline
from perception import signature


def deduplicate(datasets):
    seen=set();rows=[]
    # Continuous windows take priority over duplicate sparse scan observations.
    for index,observations in sorted(datasets,key=lambda pair:pair[0],reverse=True):
        for row in observations:
            key=(row['sessionId'],row['time'],row['imageSha256'],tuple(row['box']))
            if key in seen:continue
            seen.add(key)
            rows.append(dict(row,caseId=f'{index}:{row["caseId"]}'))
    return sorted(rows,key=lambda r:r['time'])


def causal(rows):
    snaps=timeline(rows)
    for snap in snaps:
        snap['decisions']=[dict(reason=r['reason'],value=r['rawIntegerReading'],labels=r['modelLabels'],
            time=r['time'],expiresAt=r['time']+.8) for r in rows if r['time']==snap['time']]
    return snaps


def read(root,session):
    if session!=SESSION:return {'snapshots':[]}
    root=Path(root);reports=root/'adas-recorder/reports'
    model=json.loads((reports/'20261024_sign_model/results.json').read_bytes())
    locations={0:'20261024_sign_joint/ocr-day/results.json',
               2:'20261024_sign_sequence/limit80/ocr/results.json',
               3:'20261024_sign_sequence/limit60/ocr/results.json'}
    datasets=[];source_signature=signature(root/session)
    for index,ocr_path in locations.items():
        source=Path(model['inputs'][index]['path'])
        raw=source.read_bytes();cases=json.loads(raw)
        digest=hashlib.sha256(raw).hexdigest()
        ocr=json.loads((reports/ocr_path).read_bytes())
        if digest!=model['inputs'][index]['sha256'] or digest!=ocr['inputSha256']:
            raise ValueError('Joint evidence input changed')
        if cases['sourceSignature']!=source_signature or any(c['sessionId']!=session for c in cases['cases']):
            raise ValueError('Joint evidence session changed')
        rows=aligned(cases,[r for r in model['rows'] if r['sourceIndex']==index],ocr,source.parent)
        datasets.append((index,rows))
    rows=deduplicate(datasets)
    return {'sessionId':session,'snapshots':causal(rows),'observationCount':len(rows),
            'scope':'Experimental type/OCR evidence, not effective limits; missing output is not safe-road evidence'}
