"""Multiple straight image-space candidates from sparse phone rows; no ego claim."""
from itertools import combinations
import math

MAX_POINTS=64
MAX_HYPOTHESES=128
MAX_CANDIDATES=32

def limited(stage, count):
    return dict(candidates=[],pairDiagnostics=[],egoLane='unknown',status='unknown',reason='candidate_work_limit',limitStage=stage,observedCount=count,limits=dict(points=MAX_POINTS,hypotheses=MAX_HYPOTHESES,candidates=MAX_CANDIDATES))
from lane_log import parse

def candidates(record, tolerance=.012, min_rows=4, min_span=.15):
    if type(min_rows) is not int or not 2<=min_rows<=9 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=1 for v in (tolerance,min_span)):
        raise ValueError('Invalid candidate fit parameters')
    rows=parse(record)['rows']
    points=[(i,(a+b)/2,row['y']) for i,row in enumerate(rows) for a,b in row['runs'] if b-a<=.035]
    if len(points)>MAX_POINTS:
        return limited('points',len(points))
    found={}
    for p,q in combinations(points,2):
        if abs(q[2]-p[2])<min_span:continue
        slope=(q[1]-p[1])/(q[2]-p[2]);intercept=p[1]-slope*p[2]
        selected=[]
        for i,row in enumerate(rows):
            options=[(abs(x-(slope*y+intercept)),x,y) for j,x,y in points if j==i]
            options.sort()
            if not options or options[0][0]>tolerance:continue
            # Do not silently select one of two equally plausible runs.
            if len(options)>1 and options[1][0]<=tolerance:continue
            _,x,y=options[0];selected.append((i,x,y))
        if len(selected)<min_rows:continue
        ys=[v[2] for v in selected];xs=[v[1] for v in selected]
        if max(ys)-min(ys)<min_span:continue
        ym=sum(ys)/len(ys);xm=sum(xs)/len(xs)
        m=sum((y-ym)*(x-xm) for x,y in zip(xs,ys))/sum((y-ym)**2 for y in ys);b=xm-m*ym
        residual=max(abs(x-m*y-b) for x,y in zip(xs,ys))
        if residual>tolerance:continue
        key=tuple(selected)
        found[key]=dict(slope=m,intercept=b,yMin=min(ys),yMax=max(ys),support=len(ys),maxResidual=residual,points=[dict(row=i,x=x,y=y) for i,x,y in selected])
        if len(found)>MAX_HYPOTHESES:
            return limited('hypotheses',len(found))
    # Keep largest consistent support first; eliminate only exact subsets.
    accepted=[];keys=[]
    for key,line in sorted(found.items(),key=lambda item:(-item[1]['support'],item[1]['maxResidual'])):
        if any(set(key)<=old for old in keys):continue
        keys.append(set(key));accepted.append(line)
        if len(accepted)>MAX_CANDIDATES:
            return limited('candidates',len(accepted))
    return dict(candidates=accepted,pairDiagnostics=pair_diagnostics(accepted),egoLane='unknown',scope='Straight sparse-row fits within observed span; may be road edges, arrows or markings; no metric scale',parameters=dict(tolerance=tolerance,minRows=min_rows,minSpan=min_span))


def pair_diagnostics(lines, duplicate_distance=.015, min_common_span=.1):
    """Relations between candidate fits only; never independent lane counts."""
    result=[]
    for i,j in combinations(range(len(lines)),2):
        a,b=lines[i],lines[j]
        lo=max(a['yMin'],b['yMin']);hi=min(a['yMax'],b['yMax'])
        if hi-lo<min_common_span:
            result.append(dict(candidates=[i,j],relation='insufficient_common_support'))
            continue
        delta=[(a['slope']-b['slope'])*y+a['intercept']-b['intercept'] for y in (lo,hi)]
        relation='near_duplicate' if max(map(abs,delta))<=duplicate_distance else 'crossing' if delta[0]*delta[1]<0 else 'separated'
        row=dict(candidates=[i,j],relation=relation,yMin=lo,yMax=hi,endpointSeparation=delta)
        if relation=='crossing':row['crossingY']=(b['intercept']-a['intercept'])/(a['slope']-b['slope'])
        result.append(row)
    return result
