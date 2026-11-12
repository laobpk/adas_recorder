"""OpenCV sparse optical-flow diagnostics; no vehicle identity or box synthesis."""
import math

import cv2
import numpy as np

from lamp_evidence import evidence

POLICY = {'version': 'lamp-flow-v1', 'maximumGapSeconds': .35,
          'forwardBackwardPixels': 1.5, 'pairMotionDifferencePixels': 2.5,
          'windowPixels': 15, 'pyramidLevel': 2}


def follow(source, target, points):
    if not points:
        return []
    p = np.asarray(points, dtype=np.float32).reshape(-1,1,2)
    settings = dict(winSize=(15,15), maxLevel=2,
                    criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,30,.01))
    q, status, _ = cv2.calcOpticalFlowPyrLK(source, target, p, None, **settings)
    if q is None:
        return [{'valid': False} for _ in points]
    safe = np.where(np.isfinite(q), q, p).astype(np.float32)
    back, reverse, _ = cv2.calcOpticalFlowPyrLK(target, source, safe, None, **settings)
    if back is None:
        return [{'valid': False} for _ in points]
    height,width = target.shape
    rows=[]
    for index in range(len(p)):
        pos=q[index,0]; start=p[index,0]
        error=float(np.linalg.norm(back[index,0]-start))
        valid=bool(status[index,0] and reverse[index,0] and np.all(np.isfinite(pos))
                   and math.isfinite(error) and error<=POLICY['forwardBackwardPixels']
                   and 0<=pos[0]<width and 0<=pos[1]<height)
        rows.append({'valid':valid,'from':start.tolist(),
                     'to':pos.tolist() if np.all(np.isfinite(pos)) else None,
                     'forwardBackwardPixels':error if math.isfinite(error) else None})
    return rows


def motion(previous, current, following, box, times):
    if len(times)!=3 or any(not math.isfinite(t) for t in times) or not times[0]<times[1]<times[2]:
        raise ValueError('Three increasing finite timestamps required')
    if max(times[1]-times[0],times[2]-times[1])>POLICY['maximumGapSeconds']:
        raise ValueError('Temporal context too distant')
    if any(not isinstance(a,np.ndarray) or a.dtype!=np.uint8 or a.ndim!=3 or a.shape[2]!=3 for a in (previous,current,following)):
        raise ValueError('RGB uint8 frames required')
    if previous.shape!=current.shape or following.shape!=current.shape:
        raise ValueError('Frame size mismatch')
    light=evidence(current,box)
    gray=[cv2.cvtColor(a,cv2.COLOR_RGB2GRAY) for a in (previous,current,following)]
    result={'staticPair':light['hasRedPair'] or light['hasWhitePair'],'kinds':{}}
    for kind in ('red','white'):
        points=[c['centerPixels'] for c in light['components'][kind]]
        before,after=follow(gray[1],gray[0],points),follow(gray[1],gray[2],points)
        accepted=[]
        for i,j in light['pairs'][kind]:
            if not all(rows[k]['valid'] for rows in (before,after) for k in (i,j)):
                continue
            residuals=[]
            for rows in (before,after):
                d1=np.array(rows[i]['to'])-points[i];d2=np.array(rows[j]['to'])-points[j]
                residuals.append(float(np.linalg.norm(d1-d2)))
            if max(residuals)<=POLICY['pairMotionDifferencePixels']:
                accepted.append({'indices':[i,j],'motionDifferencePixels':residuals})
        result['kinds'][kind]={'points':points,'before':before,'after':after,'consistentPairs':accepted}
    result['motionPair']=any(result['kinds'][k]['consistentPairs'] for k in ('red','white'))
    result['meaning']='Locally consistent image motion, not confirmed lamps or vehicle identity; camera motion not removed'
    return result
