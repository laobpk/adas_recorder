"""Validate causal selection over the frozen combined scene without inference."""
import argparse
import hashlib
import json
from pathlib import Path
from causal_frames import CausalFrames
from perception import signature, write_json


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    project=Path(__file__).resolve().parents[2]
    source=project/'reports/20261025_combined_scene/combined.json'
    run=json.loads(source.read_text(encoding='utf-8'))
    sig=signature(project.parent/run['sessionId'])
    assert sig==run['sourceSignature']
    # Freshness is an explicit prototype policy, not a safety-certified threshold.
    selector=CausalFrames(run,max_age_seconds=.3)
    times=[538.99]+[539+i/100 for i in range(327)]
    times+= [f['time'] for f in run['frames']]
    rows=[]
    for t in times:
        r=selector.select(t,session_id=run['sessionId'],source_signature=sig)
        if r['status']=='observed':
            assert r['sourceTime']<=t<r['sourceTime']+.3
            assert r['frame']==next(f for f in run['frames'] if f['time']==r['sourceTime'])
        else:assert r['frame'] is None
        rows.append({k:v for k,v in r.items() if k!='frame'})
    for t,expected in zip(reversed(times),reversed(rows)):
        actual=selector.select(t,session_id=run['sessionId'],source_signature=sig)
        assert {k:v for k,v in actual.items() if k!='frame'}==expected
    assert signature(project.parent/run['sessionId'])==sig
    write_json(args.output,dict(sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        parentRunId=run['id'],sourceSignature=sig,queries=len(rows),rewindChecks=len(rows),
        maxAgeSeconds=.3,futureSelected=0,rows=rows,
        scope='Offline capture-time causality; no live inference availability or event decisions'))
    print(json.dumps(dict(queries=len(rows),rewindChecks=len(rows),futureSelected=0)))


if __name__=='__main__':main()
