"""Short-lived image-space reading groups, never an effective road speed limit."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
from evaluate_vehicles import box_valid

POLICY={'maxGapSeconds':.8,'minimumScore':.85,'minimumFrames':2,'maxSizeRatio':3.,'maxCenterDiagonals':2.}


def reading(variants):
    values=set()
    for variant in variants:
        for item in variant['readings']:
            value=item.get('integerReading')
            if type(value) is int and 0<=value<=999 and item['score']>=POLICY['minimumScore']:
                values.add(value)
    return (next(iter(values)),'single_value') if len(values)==1 else (None,'conflict' if values else 'insufficient')


def compatible(a,b):
    wa,ha=a[2]-a[0],a[3]-a[1];wb,hb=b[2]-b[0],b[3]-b[1]
    if max(wa/wb,wb/wa,ha/hb,hb/ha)>POLICY['maxSizeRatio']:return False
    distance=math.hypot((a[0]+a[2]-b[0]-b[2])/2,(a[1]+a[3]-b[1]-b[3])/2)
    return distance<=POLICY['maxCenterDiagonals']*max(math.hypot(wa,ha),math.hypot(wb,hb))


def state_at(group,now):
    if not math.isfinite(now) or now<group['lastSeen']:raise ValueError('Cannot query before grouped evidence')
    return 'expired' if now>=group['expiresAt'] else ('repeated_reading' if len(group['observations'])>=POLICY['minimumFrames'] else 'single_reading')


def group_observations(observations):
    groups=[];unresolved=[];seen=set()
    ordered=sorted(copy.deepcopy(observations),key=lambda o:o['time'])
    for obs in ordered:
        key=(obs['sessionId'],obs['caseId'])
        if key in seen or not math.isfinite(obs['time']) or not box_valid(obs['box']):raise ValueError('Invalid or duplicate observation')
        seen.add(key)
        if obs['value'] is None:
            # A contradictory/unknown observation closes spatially compatible prior evidence.
            for g in groups:
                if g['sessionId']==obs['sessionId'] and 0<obs['time']-g['lastSeen']<=POLICY['maxGapSeconds'] and compatible(g['lastBox'],obs['box']):
                    g['closed']=True;g['expiresAt']=min(g['expiresAt'],obs['time'])
            unresolved.append(obs);continue
        options=[g for g in groups if not g['closed'] and g['sessionId']==obs['sessionId']
                 and g['value']==obs['value'] and 0<obs['time']-g['lastSeen'] and obs['time']<g['expiresAt']
                 and compatible(g['lastBox'],obs['box'])]
        if len(options)==1:
            target=options[0]
        else:
            target={'groupId':len(groups),'sessionId':obs['sessionId'],'value':obs['value'],
                    'firstSeen':obs['time'],'observations':[],'closed':False,
                    'applicability':'unknown','effectiveSpeedLimitKmh':None}
            groups.append(target)
        # Conflicting numbers are separate observations, not majority-vote corrections.
        for g in groups:
            if g is not target and g['sessionId']==obs['sessionId'] and g.get('lastSeen') is not None and g['value']!=obs['value'] and 0<obs['time']-g['lastSeen']<=POLICY['maxGapSeconds'] and compatible(g['lastBox'],obs['box']):
                g['closed']=True;g['expiresAt']=min(g['expiresAt'],obs['time'])
        target['observations'].append(obs)
        target.update(lastSeen=obs['time'],lastBox=obs['box'],expiresAt=obs['time']+POLICY['maxGapSeconds'])
    return {'policy':POLICY,'groups':groups,'unresolved':unresolved,
            'scope':'Geometric reading groups only; no sign identity guarantee, traffic regulation lifetime or lane applicability'}


def load_observations(candidates,ocr,context):
    by_id={r['caseId']:r for r in ocr['rows']};contexts={r['caseId']:r for r in context['rows']}
    if len(by_id)!=len(ocr['rows']) or len(contexts)!=len(context['rows']):raise ValueError('Duplicate OCR case')
    rows=[]
    for case in candidates['cases']:
        item=by_id[case['id']];extra=contexts[case['id']]
        for r in (item,extra):
            if r['sessionId']!=case['sessionId'] or abs(r['time']-case['time'])>1e-6 or r['imageSha256']!=case['frame']['imageSha256']:
                raise ValueError('Mismatched OCR source')
        value,reason=reading(item['variants'])
        rows.append({'sessionId':case['sessionId'],'caseId':case['id'],'time':case['time'],'box':case['box'],
                     'value':value,'reason':reason,'mainEvidence':item['variants'],'supplementEvidence':extra['variants']})
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('candidates',type=Path);p.add_argument('ocr',type=Path);p.add_argument('context',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Output exists')
    raw=[path.read_bytes() for path in (a.candidates,a.ocr,a.context)];c,o,x=map(json.loads,raw)
    digest=hashlib.sha256(raw[0]).hexdigest()
    if o['inputSha256']!=digest or x['inputSha256']!=digest:raise ValueError('Candidate source changed')
    result=group_observations(load_observations(c,o,x));result['inputHashes']=[hashlib.sha256(r).hexdigest() for r in raw]
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'groups':[{'value':g['value'],'frames':len(g['observations']),'first':g['firstSeen'],'last':g['lastSeen']} for g in result['groups']],
                      'unresolved':len(result['unresolved'])}))


if __name__=='__main__':main()
