"""Adjacent image-mask overlap diagnostic; no motion compensation or semantic claim."""
import math
import cv2
import numpy as np


def raster(polygons, size=(320,180), *, holes=False):
    w,h=size;mask=np.zeros((h,w),np.uint8)
    for polygon in polygons:
        if len(polygon)<3 or any(len(p)!=2 or any(not math.isfinite(v) or not 0<=v<=1 for v in p)for p in polygon):
            raise ValueError('Invalid normalized polygon')
        ring=np.array([[min(w-1,int(x*w)),min(h-1,int(y*h))] for x,y in polygon],np.int32)
        part=np.zeros_like(mask);cv2.fillPoly(part,[ring],1)
        if holes:mask^=part
        else:mask|=part
    return mask


def compare(previous,current, *, max_gap=.35):
    if previous is None:return dict(status='unknown',reason='first_sample')
    gap=current['time']-previous['time']
    if not math.isfinite(gap) or gap<=0 or gap>max_gap:
        return dict(status='unknown',reason='time_gap_or_nonmonotonic',gapSeconds=gap if math.isfinite(gap) else None)
    result=dict(status='observed',gapSeconds=gap,previousTime=previous['time'],currentTime=current['time'],
        meaning='Image overlap without motion compensation; not lane identity, accuracy or driving confidence')
    for name,key,holes in [('lane','lanes',False),('road','roadContext',True)]:
        a=previous.get(key);b=current.get(key)
        if holes:
            a=a.get('polygons') if isinstance(a,dict) else None
            b=b.get('polygons') if isinstance(b,dict) else None
        if a is None or b is None:
            result[name]=dict(status='unknown',reason='missing_output');continue
        first=raster(a,holes=holes);second=raster(b,holes=holes)
        union=int(np.count_nonzero(first|second));intersection=int(np.count_nonzero(first&second))
        result[name]=dict(status='observed' if union else 'unknown',reason='mask_overlap' if union else 'both_empty',
            iou=intersection/union if union else None,changedPixels=int(np.count_nonzero(first^second)),
            previousPixels=int(first.sum()),currentPixels=int(second.sum()),maskSize=[320,180])
    return result
