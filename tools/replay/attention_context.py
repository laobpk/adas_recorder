"""Display-only attention evidence; image center is not the ego driving path."""
import math
from road_context import contact, validate_mask


def describe(selection, mask, *, center_band=(.35,.65)):
    left,right=center_band
    if not all(math.isfinite(x) for x in center_band) or not 0<=left<right<=1:
        raise ValueError('Invalid image-center band')
    if selection['status']!='observed':
        return dict(status='unknown',reason=selection['reason'],items=[])
    frame=selection['frame']
    # Mask must explicitly belong to the selected source frame.
    if mask is None or mask['time']!=selection['sourceTime']:
        return dict(status='unknown',reason='road_mask_missing_or_misaligned',items=[
            dict(objectIndex=i,status='unknown',reason='road_mask_missing_or_misaligned')
            for i in range(len(frame['objects']))])
    validate_mask(mask['data'])
    items=[]
    for i,obj in enumerate(frame['objects']):
        item=dict(objectIndex=i,status='unknown',reason='unsupported_class',
                  egoLane='unknown',collisionRisk='unknown')
        if obj['classId'] in (0,1,2,3,5,6,7):
            evidence=contact(mask['data'],obj['box'])
            a,_,c,_=evidence['region']
            overlap=max(0,min(c,right)-max(a,left))/(c-a)
            item.update(roadContact=evidence,centerStripOverlap=overlap)
            if evidence['bottomClipped']:
                item['reason']='bottom_clipped'
            elif evidence['maskFraction']<.5:
                item['reason']='insufficient_road_overlap'
            else:
                item.update(status='center_road_candidate' if overlap>=.5 else 'other_road_candidate',
                            reason='image_strip_and_road_mask_only')
        items.append(item)
    return dict(status='observed',sourceTime=selection['sourceTime'],items=items,
                centerBand=list(center_band),policy='Display only; all detections retained; no safe/unsafe classification')
