"""Image overlap evidence only: an overlapping cone may be a real foreground object."""
import math

def valid(box):
    return isinstance(box,(list,tuple)) and len(box)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in box) and 0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1

def assess(cone,vehicles):
    if not valid(cone):return dict(status='invalid_box',maxConeCoverage=None,vehicleIndex=None)
    area=(cone[2]-cone[0])*(cone[3]-cone[1]);best=0.;index=None
    for i,v in enumerate(vehicles):
        b=v.get('box')
        if v.get('classId') not in (2,5,7) or not valid(b):continue
        overlap=max(0,min(cone[2],b[2])-max(cone[0],b[0]))*max(0,min(cone[3],b[3])-max(cone[1],b[1]))/area
        if overlap>best:best,index=overlap,i
    return dict(status='vehicle_overlap' if best>=.8 else 'partial_overlap' if best>0 else 'no_detected_overlap',maxConeCoverage=best,vehicleIndex=index,decision='retain_candidate',meaning='Image overlap cannot distinguish tail lamp false positive from real foreground cone; no overlap does not confirm cone')
