"""Red compact-shape proposals in a reviewed right-side window, not sign classification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import cv2
import numpy as np


def proposals(rgb, region=(.6,.25,1,.65)):
    a,b,c,d=region
    if not 0<=a<c<=1 or not 0<=b<d<=1:raise ValueError('Invalid region')
    h,w=rgb.shape[:2];x0=int(w*a);y0=int(h*b);yend=int(h*d);xend=int(w*c)
    roi=rgb[y0:yend,x0:xend];hsv=cv2.cvtColor(roi,cv2.COLOR_RGB2HSV)
    hue,s,v=cv2.split(hsv)
    mask=(((hue<=12)|(hue>=168))&(s>=65)&(v>=65)).astype(np.uint8)*255
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for contour in contours:
        x,y,bw,bh=cv2.boundingRect(contour);area=cv2.contourArea(contour)
        perimeter=cv2.arcLength(contour,True)
        if not 12<=bw<=200 or not 12<=bh<=200 or not .6<=bw/bh<=1.6:continue
        if area<40 or perimeter<=0 or 4*np.pi*area/perimeter**2<.35:continue
        boxes.append([max(0,x+x0-2)/w,max(0,y+y0-2)/h,min(w,x+x0+bw+2)/w,min(h,y+y0+bh+2)/h])
    return sorted(boxes)


def main():
    from PIL import Image
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frames',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--region',type=float,nargs=4,default=(.6,.25,1,.65))
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.frames.read_bytes();doc=json.loads(raw);cases=[]
    for frame in doc['frames']:
        path=args.frames.parent/frame['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=frame['imageSha256']:raise ValueError('Image changed')
        rgb=np.asarray(Image.open(path).convert('RGB'))
        for box in proposals(rgb,args.region):
            source=dict(frame,image=os.path.relpath(path.resolve(),args.output.parent.resolve()))
            cases.append({'id':f'frame-{frame["index"]:02d}-candidate-{len(cases):02d}',
                'sessionId':doc['sessionId'],'time':frame['actualTime'],'box':box,'frame':source,
                'signType':'unknown','groundTruth':False})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({'inputSha256':hashlib.sha256(raw).hexdigest(),
        'sourceSignature':doc['sourceSignature'],'scope':'Red-shape candidates in selected window only','cases':cases},indent=2),encoding='utf-8')
    print(json.dumps({'candidates':len(cases),'ids':[c['id'] for c in cases]}))


if __name__=='__main__':main()
