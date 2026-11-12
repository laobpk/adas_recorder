"""Sparse full-trip red/white candidate mining, not automatic speed sign recognition."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def main():
    import av
    import cv2
    import numpy as np
    from PIL import Image,ImageDraw
    from red_sign_candidates import proposals
    from mine_perception_cases import extract
    from perception import signature,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--step',type=float,default=10)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    if not math.isfinite(args.step) or args.step<1:raise ValueError('Invalid step')
    original=signature(args.session);all_rows=[];scanned=0
    with av.open(str(args.session/'camera.mp4')) as container:
        stream=container.streams.video[0]
        duration=float(stream.duration*stream.time_base)
        for requested in np.arange(0,max(0,duration-.2),args.step):
            image,actual=extract(container,stream,float(requested));rgb=np.asarray(image);h,w=rgb.shape[:2];scanned+=1
            for box in proposals(rgb,(0,.1,1,.7)):
                a,b,c,d=box;x1,y1,x2,y2=int(a*w),int(b*h),int(c*w),int(d*h)
                crop=rgb[y1:y2,x1:x2];ch,cw=crop.shape[:2]
                center=crop[int(ch*.2):max(int(ch*.8),1),int(cw*.2):max(int(cw*.8),1)]
                hsv=cv2.cvtColor(center,cv2.COLOR_RGB2HSV)
                white=float(((hsv[:,:,1]<90)&(hsv[:,:,2]>130)).mean())
                if white<.2:continue
                all_rows.append({'time':actual,'requestedTime':float(requested),'box':box,
                                 'whiteCenterFraction':white,'widthPixels':x2-x1,'heightPixels':y2-y1})
            if scanned%50==0:print(f'Scanned {scanned} frames; {len(all_rows)} candidates',flush=True)
        # Prefer larger candidates but cap each minute, avoiding one repeated object dominating.
        selected=[];buckets={}
        for row in sorted(all_rows,key=lambda r:r['widthPixels']*r['heightPixels'],reverse=True):
            bucket=int(row['time']//60)
            if buckets.get(bucket,0)>=2:continue
            selected.append(dict(row));buckets[bucket]=buckets.get(bucket,0)+1
            if len(selected)>=24:break
        selected.sort(key=lambda r:r['time'])
        args.output.mkdir(parents=True)
        sheet=Image.new('RGB',(1200,240*max(1,math.ceil(len(selected)/4))),'#181818')
        cases=[]
        for index,row in enumerate(selected):
            image,actual=extract(container,stream,row['time'])
            if abs(actual-row['time'])>1e-5:raise ValueError('Frame mismatch')
            name=f'frame-{index:02d}.png';image.save(args.output/name)
            source={'actualTime':actual,'image':name,'imageSha256':hashlib.sha256((args.output/name).read_bytes()).hexdigest()}
            identifier=f'candidate-{index:02d}';cases.append(dict(row,id=identifier,sessionId=args.session.name,
                frame=source,signType='unknown',groundTruth=False))
            w,h=image.size;a,b,c,d=row['box']
            crop=image.crop((max(0,int(a*w)-12),max(0,int(b*h)-12),min(w,int(c*w)+12),min(h,int(d*h)+12)))
            crop=crop.resize((crop.width*3,crop.height*3));crop.thumbnail((290,205))
            x,y=index%4*300,index//4*240;sheet.paste(crop,(x,y+30))
            ImageDraw.Draw(sheet).text((x+5,y+6),f'{identifier} | {actual:.3f}s',fill='white')
        if signature(args.session)!=original:raise ValueError('Source changed during scan')
        sheet.save(args.output/'contact.png')
        write_json(args.output/'cases.json',{'sourceSignature':original,'scannedFrames':scanned,'stepSeconds':args.step,
            'durationSeconds':duration,'scope':'Sparse red/white candidate mining; no truth or exhaustive recall',
            'allCandidates':all_rows,'cases':cases})
    print(json.dumps({'scannedFrames':scanned,'candidates':len(all_rows),'exported':len(cases)}))


if __name__=='__main__':main()
