"""Same-frame sign geometry, independent of user-provided scene interpretation."""
from itertools import combinations
from evaluate_vehicles import box_valid


def spatial_context(rows):
    if len({(r['sessionId'],r['time'],r['rgbSha256']) for r in rows})>1:
        raise ValueError('Same source frame required')
    observations=[]
    for row in rows:
        if row['reason']!='joint_candidate' or row['value'] is None:continue
        boxes=row['boxes']
        if not boxes or not all(box_valid(b) for b in boxes):raise ValueError('Invalid sign boxes')
        # Mean of source boxes is descriptive geometry, not a new detector box.
        box=[sum(b[i] for b in boxes)/len(boxes) for i in range(4)]
        x,y=(box[0]+box[2])/2,(box[1]+box[3])/2
        observations.append(dict(value=row['value'],center=[x,y],height=box[3]-box[1],
                                 sourceBoxes=boxes,centerDistance=abs(x-.5)))
    observations.sort(key=lambda x:x['center'][0])
    pairs=[]
    for a,b in combinations(observations,2):
        dx=b['center'][0]-a['center'][0];dy=b['center'][1]-a['center'][1]
        pairs.append(dict(leftValue=a['value'],rightValue=b['value'],deltaX=dx,deltaY=dy,
                          absoluteDeltaYInMeanHeights=abs(dy)/((a['height']+b['height'])/2)))
    return dict(observations=observations,pairs=pairs,effectiveSpeedLimitKmh=None,
                applicability='unknown',policy='Same-frame geometry only; no route choice or center-based limit selection')


def dual_branch_note():
    return dict(source='user',recordedOn='2026-10-28',scope='scene_not_per_frame_truth',
                text='用户场景备注：80对应高速主路，40对应匝道；本车选择哪条分支尚未确认。',
                bindings=[dict(value=80,branch='main_road'),dict(value=40,branch='ramp')],
                effectiveSpeedLimitKmh=None)
