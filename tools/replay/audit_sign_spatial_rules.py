"""Coordinate-only sensitivity checks; synthetic variants are not new road evidence."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
from sign_spatial_context import spatial_context
from merge_sign_sources import load,merge
from perception import write_json,signature


def transformed(rows, *, dx=0, dy=0, scale=1, mirror=False):
    result=copy.deepcopy(rows)
    for row in result:
        boxes=[]
        for a,b,c,d in row['boxes']:
            a,c=.5+(a-.5)*scale+dx,.5+(c-.5)*scale+dx
            b,d=.5+(b-.5)*scale+dy,.5+(d-.5)*scale+dy
            if mirror:a,c=1-c,1-a
            boxes.append([a,b,c,d])
        row['boxes']=boxes
        # No claim that these coordinates refer to the real image pixels.
        row['rgbSha256']='synthetic-coordinate-fixture'
    return result


def nearest(context):
    observations=context['observations']
    if not observations:return None
    ordered=sorted(observations,key=lambda o:o['centerDistance'])
    if len(ordered)>1 and abs(ordered[0]['centerDistance']-ordered[1]['centerDistance'])<1e-12:return None
    return ordered[0]['value']


def check_cases(rows):
    baseline=spatial_context(rows);original=copy.deepcopy(rows)
    if len(baseline['observations'])!=2:raise ValueError('Two accepted observations required')
    midpoint=sum(o['center'][0] for o in baseline['observations'])/2
    cases=[('original',copy.deepcopy(rows),False),
           ('input_order_reversed',copy.deepcopy(rows[::-1]),False),
           ('shift_left_7_percent',transformed(rows,dx=-.07),True),
           ('shift_right_7_percent',transformed(rows,dx=.07),True),
           ('shift_down_10_percent',transformed(rows,dy=.1),True),
           ('uniform_scale_0_8',transformed(rows,scale=.8),True),
           ('mirror',transformed(rows,mirror=True),True),
           ('equal_center_distance',transformed(rows,dx=.5-midpoint),True),
           ('only_left_observation',copy.deepcopy(rows[:1]),True),
           ('no_observations',[],True)]
    conflict=copy.deepcopy(rows);conflict[0]['reason']='type_conflict'
    cases.append(('left_type_conflict',conflict,True))
    results=[]
    for name,fixture,synthetic in cases:
        result=spatial_context(fixture)
        assert result['effectiveSpeedLimitKmh'] is None and result['applicability']=='unknown'
        if name=='input_order_reversed':assert result==baseline
        if name in ('shift_left_7_percent','shift_right_7_percent','shift_down_10_percent','mirror','uniform_scale_0_8'):
            assert abs(result['pairs'][0]['absoluteDeltaYInMeanHeights']-baseline['pairs'][0]['absoluteDeltaYInMeanHeights'])<1e-12
        if name.startswith('shift_'):
            assert abs(result['pairs'][0]['deltaX']-baseline['pairs'][0]['deltaX'])<1e-12
        if name=='mirror':assert result['pairs'][0]['leftValue']==baseline['pairs'][0]['rightValue']
        if name in ('only_left_observation','no_observations','left_type_conflict'):assert not result['pairs']
        if name=='equal_center_distance':assert nearest(result) is None
        results.append(dict(case=name,synthetic=synthetic,nearestCenterValueForDiagnosticOnly=nearest(result),context=result))
    assert rows==original
    assert next(r for r in results if r['case']=='original')['nearestCenterValueForDiagnosticOnly']!=next(r for r in results if r['case']=='shift_left_7_percent')['nearestCenterValueForDiagnosticOnly']
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    project=Path(__file__).resolve().parents[2];root=project.parent
    base=project/'reports/20261025_dual_sign_window'
    manifest=json.loads((base/'scan/frames.json').read_text(encoding='utf-8'))
    assert signature(root/manifest['sessionId'])==manifest['sourceSignature']
    rows=merge(load(base/'joint.json',base/'model/results.json'))
    groups={t:[r for r in rows if r['time']==t and r['value'] is not None] for t in sorted({r['time'] for r in rows})}
    candidates=[r for r in groups.values() if len(r)==2]
    assert len(candidates)==1
    selected=sorted(candidates[0],key=lambda r:sum(b[0]+b[2] for b in r['boxes'])/len(r['boxes']))
    results=check_cases(selected)
    rejected=[]
    for key,value in [('time',selected[0]['time']+1),('sessionId','other'),('rgbSha256','other')]:
        fixture=copy.deepcopy(selected);fixture[1][key]=value
        try:spatial_context(fixture)
        except ValueError:rejected.append(key)
        else:raise AssertionError('Mixed source accepted')
    assert signature(root/manifest['sessionId'])==manifest['sourceSignature']
    write_json(args.output,dict(schemaVersion=1,sessionId=manifest['sessionId'],sourceTime=selected[0]['time'],
        sourceSignature=manifest['sourceSignature'],sourceHashes={str(p.relative_to(base)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [base/'joint.json',base/'model/results.json',base/'scan/frames.json']},
        scope='Coordinate-only sensitivity experiment; no new images, no detector rerun, no route ground truth',
        cases=results,mixedSourceRejected=rejected,allEffectiveLimitsUnknown=True))
    print(json.dumps([dict(case=r['case'],nearest=r['nearestCenterValueForDiagnosticOnly']) for r in results]))


if __name__=='__main__':main()
