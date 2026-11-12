"""Causal, mutually unique short-term association of merged direct observations."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from refinement import iou
from evaluate_vehicles import box_valid
from merge_sign_sources import load,merge


def compatible(a,b):
    return all(iou(x,y)>=.2 for x in a['boxes'] for y in b['boxes'])


def timeline(rows,frame_times):
    times=sorted(set(frame_times))
    if any(not math.isfinite(t) for t in times):raise ValueError('Invalid frame time')
    if len({r['sessionId'] for r in rows})>1:raise ValueError('One session required')
    if any(r['time'] not in times or not r['boxes'] or not all(box_valid(b) for b in r['boxes']) for r in rows):
        raise ValueError('Missing frame or invalid boxes')
    previous=[];snapshots=[];last_time=None
    for t in times:
        current=[r for r in rows if r['time']==t]
        active=previous if last_time is not None and t-last_time<.8 else []
        # Associate by geometry before examining numbers, preventing cherry-picked identity.
        links=[[j for j,p in enumerate(active) if compatible(r,p)] for r in current]
        reverse=[[i for i,js in enumerate(links) if j in js] for j in range(len(active))]
        next_rows=[];items=[];decisions=[]
        for i,row in enumerate(current):
            count=1;reason=row['reason'];value=row['value']
            continuity='new_sequence'
            if previous and not active:continuity='gap_reset'
            elif active:continuity='spatial_reset'
            ambiguous=len(links[i])>1 or any(len(reverse[j])>1 for j in links[i])
            if ambiguous:
                reason='temporal_ambiguity';value=None
                continuity='ambiguous'
            elif value is not None and len(links[i])==1:
                prior=active[links[i][0]]
                if prior['value']==value:
                    count=prior['count']+1;continuity='continued'
                else:continuity='number_changed'
            updated=dict(row,value=value,count=count)
            # Unknown/absent observations break continuity; no hidden state bridges them.
            if value is not None:
                next_rows.append(updated)
                items.append(dict(value=value,count=count,time=t,expiresAt=t+.8,sourceCount=row['sourceCount'],continuity=continuity))
            decisions.append(dict(time=t,reason=reason,value=value,rawIntegerReading=row['rawIntegerReading'],
                                  sourceCount=row['sourceCount']))
        snapshots.append(dict(time=t,items=items,decisions=decisions))
        previous=next_rows;last_time=t
    return snapshots


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('frames',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--input',action='append',nargs=2,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Output exists')
    frame_raw=a.frames.read_bytes();frames=json.loads(frame_raw)
    rows=merge([r for joint,model in a.input for r in load(joint,model)])
    if any(r['sessionId']!=frames['sessionId'] for r in rows):raise ValueError('Session mismatch')
    result=timeline(rows,[f['actualTime'] for f in frames['frames']])
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(scope='Direct evidence continuity only; no vehicle command or effective limit',
        framesSha256=hashlib.sha256(frame_raw).hexdigest(),inputs=[
        dict(jointSha256=hashlib.sha256(j.read_bytes()).hexdigest(),modelSha256=hashlib.sha256(m.read_bytes()).hexdigest()) for j,m in a.input],
        policy={'maxGapSeconds':.8,'minimumPairwiseIoU':.2,'missingSampleBreaksContinuity':True},snapshots=result),indent=2),encoding='utf-8')
    print(json.dumps([{'time':s['time'],'items':[(i['value'],i['count']) for i in s['items']]} for s in result]))


if __name__=='__main__':main()
