"""Image-space road-mask context; never ego-lane or collision classification."""
import math
import cv2
import numpy as np

from evaluate_vehicles import box_valid


def validate_mask(mask):
    if not isinstance(mask,np.ndarray) or mask.ndim!=2 or min(mask.shape)==0 or not np.isin(mask,[0,1]).all():
        raise ValueError('Nonempty binary road mask required')


def contact(mask,box):
    validate_mask(mask)
    if not box_valid(box):raise ValueError('Normalized valid box required')
    h,w=mask.shape;a,b,c,d=box
    # Narrow strip around the image-space box bottom, not a physical tire contact estimate.
    left=max(0,math.floor((a+.2*(c-a))*w));right=min(w,max(left+1,math.ceil((c-.2*(c-a))*w)))
    top=max(0,math.floor(d*h)-2);bottom=min(h,max(top+1,math.floor(d*h)+3))
    region=mask[top:bottom,left:right]
    return {'maskFraction':round(float(region.mean()),6),'samplePixels':int(region.size),
            'region':[left/w,top/h,right/w,bottom/h], 'bottomClipped':d>=1,
            'meaning':'Box-bottom image strip overlap; not ego lane, true ground contact or collision risk'}


def polygons(mask):
    validate_mask(mask);h,w=mask.shape
    contours,_=cv2.findContours(mask.astype(np.uint8),cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    rings=[]
    for contour in contours:
        if cv2.contourArea(contour)<2:continue
        points=cv2.approxPolyDP(contour,.8,True).reshape(-1,2)
        if len(points)>=3:rings.append([[round(float(x)/w,6),round(float(y)/h,6)] for x,y in points])
    return rings
