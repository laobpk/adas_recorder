"""Offline type/OCR/time conjunction; never an effective driving speed limit."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from PIL import Image
from group_sign_observations import reading, group_observations


def combine(branches, variants):
    if sorted(b['mode'] for b in branches) != ['context','full']:
        raise ValueError('Exactly one full and one context result required')
    labels = {m['modelClass'] for b in branches for m in b['matches']}
    value, ocr_reason = reading(variants)
    if 'P-127' in labels and labels != {'P-127'}:
        reason = 'type_conflict'
    elif 'P-127' not in labels:
        reason = 'no_speed_type_evidence'
    elif value is None:
        reason = 'ocr_'+ocr_reason
    else:
        reason = 'joint_candidate'
    return dict(value=value if reason=='joint_candidate' else None,
                rawIntegerReading=value,reason=reason,modelLabels=sorted(labels),
                objectType='unknown',applicability='unknown',effectiveSpeedLimitKmh=None)


def aligned(cases, branches, ocr, base):
    expected = {c['id'] for c in cases['cases']}
    if len(expected)!=len(cases['cases']): raise ValueError('Duplicate cases')
    by_id={r['caseId']:r for r in ocr['rows']}
    if len(by_id)!=len(ocr['rows']) or set(by_id)!=expected:
        raise ValueError('OCR coverage must exactly match cases')
    if {b['caseId'] for b in branches}!=expected: raise ValueError('Model coverage mismatch')
    result=[]
    for case in cases['cases']:
        frame=case.get('frame') or case['context'][1]
        path=base/frame['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=frame['imageSha256']:
            raise ValueError('Source image changed')
        with Image.open(path) as im: w,h=im.size
        a,b,c,d=case['box']
        crop=[math.floor(a*w),math.floor(b*h),math.ceil(c*w),math.ceil(d*h)]
        item=by_id[case['id']]
        models=[r for r in branches if r['caseId']==case['id']]
        for row in models+[item]:
            if row['sessionId']!=case['sessionId'] or row['time']!=case['time'] or row['imageSha256']!=frame['imageSha256']:
                raise ValueError('Mismatched evidence')
        if frame['actualTime']!=case['time'] or list(item['cropPixels'])!=crop:
            raise ValueError('OCR crop/time mismatch')
        if any(r['candidateBox']!=case['box'] for r in models): raise ValueError('Model candidate mismatch')
        evidence=combine(models,item['variants'])
        result.append(dict(evidence,sessionId=case['sessionId'],caseId=case['id'],time=case['time'],
            box=case['box'],imageSha256=frame['imageSha256'],branches=models,ocrEvidence=item['variants']))
    return result


def snapshots(rows):
    result=[]
    for t in sorted({r['time'] for r in rows}):
        grouped=group_observations([r for r in rows if r['time']<=t])
        result.append({'time':t,'active':[dict(value=g['value'],frames=len(g['observations']),
            firstSeen=g['firstSeen'],lastSeen=g['lastSeen'],expiresAt=g['expiresAt'])
            for g in grouped['groups'] if g['expiresAt']>t]})
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',type=Path);p.add_argument('output',type=Path)
    p.add_argument('ocr',type=Path,nargs='+')
    args=p.parse_args()
    if args.output.exists(): raise ValueError('Output exists')
    modelraw=args.model.read_bytes();model=json.loads(modelraw)
    outputs=[];seen=set()
    for path in args.ocr:
        raw=path.read_bytes();ocr=json.loads(raw)
        indices=[i for i,s in enumerate(model['inputs']) if s['sha256']==ocr['inputSha256']]
        if len(indices)!=1 or indices[0] in seen: raise ValueError('Ambiguous or duplicate source')
        index=indices[0];seen.add(index)
        source=Path(model['inputs'][index]['path']);case_raw=source.read_bytes()
        if hashlib.sha256(case_raw).hexdigest()!=ocr['inputSha256']: raise ValueError('Candidate file changed')
        rows=aligned(json.loads(case_raw),[r for r in model['rows'] if r['sourceIndex']==index],ocr,source.parent)
        grouped=group_observations(rows)
        outputs.append(dict(sourceIndex=index,ocrSha256=hashlib.sha256(raw).hexdigest(),
                            rows=rows,grouped=grouped,snapshots=snapshots(rows)))
        print(json.dumps({'source':index,'accepted':[(r['caseId'],r['value']) for r in rows if r['value'] is not None],
            'groups':[(g['value'],len(g['observations'])) for g in grouped['groups']],
            'unresolved':len(grouped['unresolved'])}))
    args.output.write_text(json.dumps(dict(modelEvidenceSha256=hashlib.sha256(modelraw).hexdigest(),
        scope='Development evidence conjunction only; datasets evaluated separately; no independent accuracy',
        datasets=outputs),ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
