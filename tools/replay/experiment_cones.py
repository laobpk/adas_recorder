"""Offline Coneslayer candidate, never replaces phone/default detection."""
import argparse,json,time,hashlib
from pathlib import Path
import av,cv2,numpy as np,onnxruntime as ort
from PIL import Image,ImageDraw

class ConeDetector:
    def __init__(self,path):
        opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(path),opts,providers=['CPUExecutionProvider'])
        if self.session.get_inputs()[0].shape != [1,3,416,416]:raise ValueError('Unexpected input')
    def infer(self,rgb,threshold=.54):
        h,w=rgb.shape[:2];scale=min(416/w,416/h);nw,nh=round(w*scale),round(h*scale)
        left,top=round((416-nw)/2-.1),round((416-nh)/2-.1)
        im=np.full((416,416,3),114,dtype=np.uint8);im[top:top+nh,left:left+nw]=cv2.resize(rgb,(nw,nh))
        tensor=np.ascontiguousarray(im.transpose(2,0,1)[None],dtype=np.float32)/255
        raw=self.session.run(['output'],{'images':tensor})[0][0]
        if raw.shape!=(10647,6) or not np.isfinite(raw).all():raise ValueError('Unexpected output')
        scores=raw[:,4]*raw[:,5];idx=np.flatnonzero(scores>=threshold);b=raw[idx,:4].copy()
        b[:,:2]-=b[:,2:]/2
        keep=cv2.dnn.NMSBoxes(b.tolist(),scores[idx].tolist(),threshold,.50)
        result=[]
        for k in np.asarray(keep).reshape(-1):
            x,y,bw,bh=b[k];box=[max(0,(x-left)/scale/w),max(0,(y-top)/scale/h),min(1,(x+bw-left)/scale/w),min(1,(y+bh-top)/scale/h)]
            if box[2]>box[0] and box[3]>box[1]:result.append(dict(label='cone_candidate',box=[float(v) for v in box],score=float(scores[idx[k]])))
        return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('session',type=Path);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--scan-step',type=int,default=0);args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    model=Path(__file__).parent/'models/coneslayer-experiment/coneslayer-simplified.onnx';engine=ConeDetector(model)
    targets=list(range(2190,2220))+[1,10,396,753,1007,1491,1847,2564,2923,3287,3644]
    c=av.open(str(args.session/'camera.mp4'));s=c.streams.video[0];rows=[];tiles=[]
    if args.scan_step:
        if args.scan_step<1:raise ValueError('Positive scan step required')
        targets=list(range(0,int(s.duration*s.time_base),args.scan_step))
    for target in sorted(targets):
        c.seek(int(target/float(s.time_base)),stream=s,backward=True)
        for frame in c.decode(s):
            t=float(frame.pts*s.time_base)
            if t>=target:break
        rgb=frame.to_ndarray(format='rgb24');begin=time.perf_counter();objects=engine.infer(rgb);ms=(time.perf_counter()-begin)*1000
        rows.append(dict(time=t,requested=target,objects=objects,pipelineMs=ms,role='construction_development' if 2190<=target<2220 else 'context_probe_not_labelled_negative',rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest()))
        im=Image.fromarray(rgb).resize((640,360));d=ImageDraw.Draw(im)
        for o in objects:
            b=o['box'];xy=(b[0]*640,b[1]*360,b[2]*640,b[3]*360);d.rectangle(xy,outline='orange',width=2);d.text((xy[0],xy[1]),f"cone {o['score']:.2f}",fill='yellow',stroke_width=1,stroke_fill='black')
        d.rectangle((0,0,640,20),fill='black');d.text((3,3),f'{t:.3f}s | {len(objects)} candidates',fill='white');im.save(args.output/f'{target}.jpg')
        if (args.scan_step and objects) or (not args.scan_step and (target%5==0 or target<2190 or target>=2220)):tiles.append(im)
    for offset in range(0,len(tiles),12):
        group=tiles[offset:offset+12];sheet=Image.new('RGB',(1280,360*((len(group)+1)//2)))
        for i,im in enumerate(group):sheet.paste(im,((i%2)*640,(i//2)*360))
        sheet.save(args.output/f'sheet-{offset//12+1}.jpg')
    result=dict(modelSha256=hashlib.sha256(model.read_bytes()).hexdigest(),threshold=.54,nmsIoU=.5,input='RGB /255, fixed 416 square letterbox 114',frames=rows,scope='Unlabelled offline candidate; not accuracy or phone timing')
    (args.output/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print('completed',len(rows),flush=True)
if __name__=='__main__':main()
