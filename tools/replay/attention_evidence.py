"""Independent image-position and road-support evidence; no relevance filter."""
import math
from evaluate_vehicles import box_valid
from road_context import contact, validate_mask


def describe(selection, mask):
    if selection['status']!='observed':
        return dict(status='unknown',reason=selection['reason'],items=[])
    aligned=mask is not None and mask['time']==selection['sourceTime']
    if aligned:validate_mask(mask['data'])
    items=[]
    for index,obj in enumerate(selection['frame']['objects']):
        box=obj['box']
        if not box_valid(box):raise ValueError('Invalid box')
        a,b,c,d=box
        lo,hi=a+.2*(c-a),c-.2*(c-a)
        overlap=max(0,min(hi,.65)-max(lo,.35))/(hi-lo)
        item=dict(objectIndex=index,imagePosition='center' if overlap>=.5 else 'other',
                  centerStripOverlap=overlap,roadSupport='unknown',
                  reason='road_mask_missing_or_misaligned',egoLane='unknown',collisionRisk='unknown')
        if obj['classId'] not in (0,1,2,3,5,6,7):
            item.update(roadSupport='not_evaluated',reason='unsupported_class')
        elif aligned:
            data=mask['data'];h,w=data.shape
            item['contact']=contact(data,box)
            # Bounded band immediately below the box; never search until road is found.
            depth=min(.025,max(.005,.1*(d-b)))
            y1=math.ceil(d*h);y2=min(h,math.ceil((d+depth)*h))
            x1=max(0,math.floor(lo*w));x2=min(w,math.ceil(hi*w))
            if d+depth>1 or y2<=y1:
                item['reason']='below_region_clipped'
            else:
                region=data[y1:y2,x1:x2]
                fraction=float(region.mean())
                item['below']=dict(region=[x1/w,y1/h,x2/w,y2/h],depth=depth,
                                   samplePixels=int(region.size),maskFraction=fraction)
                direct=item['contact']['maskFraction']>=.5
                nearby=fraction>=.5
                item.update(roadSupport='direct' if direct else ('below_only' if nearby else 'unknown'),
                            reason='direct_strip' if direct else ('below_box_context_only' if nearby else 'insufficient_support'))
        items.append(item)
    return dict(status='observed',sourceTime=selection['sourceTime'],items=items,
                policy='Independent evidence; center is not ego lane; below-only is not physical contact; no objects filtered')
