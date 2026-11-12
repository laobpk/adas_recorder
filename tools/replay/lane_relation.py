"""Local image-space boundary-pair evidence, not an ego-lane estimate."""
import math
from evaluate_vehicles import box_valid


def spans(polygon,y):
    xs=[]
    for (x1,y1),(x2,y2) in zip(polygon,polygon[1:]+polygon[:1]):
        if min(y1,y2)<=y<max(y1,y2):
            xs.append(x1+(y-y1)*(x2-x1)/(y2-y1))
    xs.sort()
    return list(zip(xs[::2],xs[1::2]))


def boundary_pair(polygons,y):
    if not .45<=y<=.85:return None
    candidates=[]
    for i,p in enumerate(polygons):
        if max(v[1] for v in p)-min(v[1] for v in p)<.08:continue
        for a,b in spans(p,y):
            if 0<b-a<=.035:candidates.append((a,b,i))
    # Any candidate crossing the seed makes the local interpretation ambiguous.
    if any(a<=.5<=b for a,b,_ in candidates):return None
    left=sorted((v for v in candidates if v[1]<.5),key=lambda v:v[1],reverse=True)
    right=sorted((v for v in candidates if v[0]>.5),key=lambda v:v[0])
    if not left or not right:return None
    l,r=left[0],right[0]
    if l[2]==r[2] or not .08<=r[0]-l[1]<=.85:return None
    if len(left)>1 and l[1]-left[1][1]<.015:return None
    if len(right)>1 and right[1][0]-r[0]<.015:return None
    return dict(left=l[1],right=r[0],polygonIds=[l[2],r[2]],y=y)


def shape_evidence(polygon):
    ys=[p[1] for p in polygon];lo,hi=min(ys),max(ys)
    rows=[dict(y=lo+(hi-lo)*q/10,spans=spans(polygon,lo+(hi-lo)*q/10)) for q in range(1,10)]
    reasons=[]
    if hi-lo<.12:reasons.append('short_vertical_support')
    if any(len(r['spans'])!=1 for r in rows):reasons.append('branch_or_gap')
    if any(sum(b-a for a,b in r['spans'])>.035 for r in rows):reasons.append('wide_section')
    return dict(accepted=not reasons,reasons=reasons,verticalSpan=hi-lo,rows=rows,
                meaning='Shape gate only; rejection does not prove arrow and acceptance does not prove lane')


def describe(selection, *, shape_gate=False):
    if selection['status']!='observed':return dict(status='unknown',reason=selection['reason'],items=[])
    frame=selection['frame'];polygons=frame['lanes']
    for p in polygons:
        if len(p)<3 or any(len(v)!=2 or any(not math.isfinite(x) or not 0<=x<=1 for x in v) for v in p):
            raise ValueError('Invalid normalized lane polygon')
    shapes=[shape_evidence(p) for p in polygons] if shape_gate else None
    items=[]
    for i,obj in enumerate(frame['objects']):
        if not box_valid(obj['box']):raise ValueError('Invalid box')
        item=dict(objectIndex=i,relation='unknown',reason='boundary_pair_missing_or_ambiguous',egoLane='unknown',collisionRisk='unknown')
        a,b,c,d=obj['box']
        if obj['classId'] not in (0,1,2,3,5,6,7):item['reason']='unsupported_class'
        else:
            rows=[boundary_pair(polygons,y) for y in (d-.01,d,d+.01)]
            if all(rows) and all(r['polygonIds']==rows[1]['polygonIds'] for r in rows):
                if all(abs(r[k]-rows[1][k])<=.04 for r in rows for k in ('left','right')):
                    pair=rows[1];lo=a+.2*(c-a);hi=c-.2*(c-a)
                    relation='inside_pair' if lo>=pair['left'] and hi<=pair['right'] else ('left_of_pair' if hi<pair['left'] else ('right_of_pair' if lo>pair['right'] else 'crosses_boundary'))
                    item.update(relation=relation,reason='local_three_row_support',pair=pair,contactStrip=[lo,d,hi,d])
                    if shape_gate and any(not shapes[j]['accepted'] for j in pair['polygonIds']):
                        item.update(relation='unknown',reason='boundary_shape_rejected',rejectedPair=item.pop('pair'))
        items.append(item)
    result=dict(status='observed',sourceTime=selection['sourceTime'],items=items,
        policy='Nearest narrow boundary pair around image x=0.5; three-row same-polygon support; no extrapolation; NOT ego lane or path')
    if shape_gate:result.update(shapeGateVersion=1,polygonShapes=shapes)
    return result
