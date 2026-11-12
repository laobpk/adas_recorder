"""Read-only causal sign evidence for explicitly registered experimental sequences."""
import hashlib
import json
from pathlib import Path
from group_sign_observations import group_observations,load_observations
from perception import signature

SESSION='20261023_073854'


def timeline(observations):
    snapshots=[]
    for time in sorted({o['time'] for o in observations}):
        result=group_observations([o for o in observations if o['time']<=time])
        visible=[]
        for group in result['groups']:
            if time>=group['expiresAt']:continue
            last=group['observations'][-1]
            texts=sorted({r['text'] for v in last.get('supplementEvidence',[]) for r in v['readings']
                          if r['score']>=.85 and r.get('integerReading') is None})
            visible.append({'value':group['value'],'count':len(group['observations']),
                            'time':group['lastSeen'],'expiresAt':group['expiresAt'],'box':group['lastBox'],
                            'supplementText':texts,'applicability':'unknown'})
        snapshots.append({'time':time,'items':visible})
    return snapshots


def read(root,session):
    if session!=SESSION:return {'snapshots':[],'imageSize':None}
    root=Path(root);base=root/'adas-recorder/reports/20261024_sign_sequence'
    observations=[]
    for name in ('limit80','limit60'):
        folder=base/name
        raw=(folder/'candidates.json').read_bytes();cases=json.loads(raw)
        if cases['sourceSignature']!=signature(root/session):raise ValueError('Sign evidence source changed')
        o=json.loads((folder/'ocr/results.json').read_text(encoding='utf-8'))
        x=json.loads((folder/'ocr-context/results.json').read_text(encoding='utf-8'))
        if any(r['inputSha256']!=hashlib.sha256(raw).hexdigest() for r in (o,x)):raise ValueError('Sign candidates changed')
        observations.extend(load_observations(cases,o,x))
    return {'sessionId':session,'snapshots':timeline(observations),'imageSize':[1280,720],
            'scope':'Selected offline observations, not effective speed limits'}
