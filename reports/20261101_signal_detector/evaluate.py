import cv2,numpy as np,onnxruntime as ort,json,time
from pathlib import Path
p=Path('reports/20261101_signal_detector');src=Path('reports/20261031_signal_windows');opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1;e=ort.InferenceSession('tools/replay/models/autoware-detector-experiment/yolox_s_car_ped_tl_detector_960_960_batch_1.onnx',opts,providers=['CPUExecutionProvider']);grids=[];strides=[]
for s in (8,16,32):
 y,x=np.mgrid[:960//s,:960//s];grids.append(np.stack((x,y),axis=-1).reshape(-1,2));strides.extend([s]*x.size)
grid=np.concatenate(grids);stride=np.array(strides)[:,None];results=[]
for r in json.loads((src/'frames.json').read_text(encoding='utf-8')):
 im=cv2.imread(str(src/r['file']));h,w=im.shape[:2];scale=min(960/w,960/h);canvas=np.full((960,960,3),114,np.float32);res=cv2.resize(im,(int(w*scale),int(h*scale)));canvas[:res.shape[0],:res.shape[1]]=res;t=time.perf_counter();raw=e.run(None,{'images':canvas.transpose(2,0,1)[None]})[0][0];assert raw.shape==(18900,8) and np.isfinite(raw).all();scores=raw[:,4,None]*raw[:,5:];ids,classes=np.where(scores>.35);boxes=[];conf=[];labels=[]
 for i,c in zip(ids,classes):
  xy=(raw[i,:2]+grid[i])*stride[i];wh=np.exp(raw[i,2:4])*stride[i];boxes.append([*(xy-wh/2),*wh]);conf.append(float(scores[i,c]));labels.append(int(c))
 keep=cv2.dnn.NMSBoxes(boxes,conf,.35,.7) if boxes else [];obs=[]
 for k in np.array(keep).reshape(-1):
  x,y,bw,bh=boxes[k];b=[max(0,x/scale/w),max(0,y/scale/h),min(1,(x+bw)/scale/w),min(1,(y+bh)/scale/h)];obs.append(dict(box=b,score=conf[k],classId=labels[k]))
 results.append(dict(time=r['time'],file=r['file'],objects=obs,elapsedMs=(time.perf_counter()-t)*1000))
 for o in obs:
  a,b,c,d=o['box'];cv2.rectangle(im,(int(a*w),int(b*h)),(int(c*w),int(d*h)),(0,255,255),2);cv2.putText(im,f"TL{o['classId']} {o['score']:.2f}",(int(a*w),max(16,int(b*h)-5)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,255),1)
 if int(r['requested']) in [210,240,360,390,480,488,490]:cv2.imwrite(str(p/f"det-{r['requested']}.jpg"),im)
(p/'detections.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print('frames',len(results),'detections',sum(len(r['objects'])for r in results),'frames with detections',sum(bool(r['objects'])for r in results))
