"""Experimental same-frame candidate fusion. No lamp-state or applicability decision."""
import math

def iou(a, b):
    intersection=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection
    return intersection/union if union>0 else 0

def merge(candidates, threshold=.5):
    """One-to-one cross-branch pairing; never merge different frames or same branch."""
    if not 0 < threshold <= 1:
        raise ValueError('invalid IoU threshold')
    groups={}
    for c in candidates:
        b=c['box']
        if (len(b)!=4 or not all(math.isfinite(x) for x in b)
                or not 0<=b[0]<b[2]<=1 or not 0<=b[1]<b[3]<=1
                or c['source'] not in ('baseline','roi') or not math.isfinite(c['score'])):
            raise ValueError('invalid candidate')
        groups.setdefault((c['session'],c['time']),[]).append(c)
    output=[]
    for key, rows in groups.items():
        left=[c for c in rows if c['source']=='baseline'];right=[c for c in rows if c['source']=='roi']
        edges=sorted([(iou(a['box'],b['box']),i,j) for i,a in enumerate(left) for j,b in enumerate(right)],reverse=True)
        used_a=set();used_b=set();pairs=[]
        for overlap,i,j in edges:
            if overlap>=threshold and i not in used_a and j not in used_b:
                used_a.add(i);used_b.add(j);pairs.append([left[i],right[j]])
        pairs += [[a] for i,a in enumerate(left) if i not in used_a]
        pairs += [[b] for j,b in enumerate(right) if j not in used_b]
        for members in pairs:
            best=max(members,key=lambda c:c['score'])
            output.append(dict(session=key[0],time=key[1],box=best['box'],score=best['score'],
                members=members,signalState='unknown',applicability='unknown'))
    return sorted(output,key=lambda c:(c['session'],c['time'],-c['score']))
