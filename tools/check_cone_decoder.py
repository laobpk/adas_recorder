"""Cross-language decoder regression against the existing OpenCV cone pipeline."""
import json,os,subprocess
from pathlib import Path
import cv2,numpy as np,onnxruntime as ort
p=Path('reports/20261104_cone_decoder');java=str(Path(os.environ['JAVA_HOME'])/'bin/java.exe')
opts=ort.SessionOptions();opts.intra_op_num_threads=4
session=ort.InferenceSession('tools/replay/models/coneslayer-experiment/coneslayer-simplified.onnx',opts,providers=['CPUExecutionProvider'])
tensor=np.fromfile('reports/20261103_cone_phone/input.f32',dtype='<f4').reshape(1,3,416,416)
real=session.run(['output'],{'images':tensor})[0][0];results=[]
def expected(raw,w,h):
 score=raw[:,4]*raw[:,5];ids=np.flatnonzero(score>=.54);b=raw[ids,:4].copy();b[:,:2]-=b[:,2:]/2
 keep=cv2.dnn.NMSBoxes(b.tolist(),score[ids].tolist(),.54,.5)
 scale=min(416/w,416/h);left=round((416-round(w*scale))/2-.1);top=round((416-round(h*scale))/2-.1);out=[]
 for k in np.asarray(keep).reshape(-1):
  x,y,bw,bh=b[k];box=[max(0,(x-left)/scale/w),max(0,(y-top)/scale/h),min(1,(x+bw-left)/scale/w),min(1,(y+bh-top)/scale/h),float(score[ids[k]])]
  if box[2]>box[0] and box[3]>box[1]:out.append([float(v) for v in box])
 return out
rng=np.random.default_rng(1104);random=np.zeros((10647,6),np.float32);random[:200,:2]=rng.uniform(0,416,(200,2));random[:200,2:4]=rng.uniform(5,150,(200,2));random[:200,4:]=rng.uniform(.6,1,(200,2));random[200:210]=random[:10]
boundary=np.zeros_like(random);boundary[:5]=[[200,200,100,100,.54,1],[200,200,100,100,.8,1],[201,201,100,100,.8,1],[10,10,100,100,.9,1],[400,400,40,40,.7,1]]
for name,raw,w,h in [('real',real,1280,720),('random-wide',random,1280,720),('random-tall',random,720,1280),('random-square',random,640,640),('boundary',boundary,640,360),('empty',np.zeros_like(random),640,360)]:
 path=p/(name+'.f32');raw.astype('<f4').tofile(path);reference=expected(raw,w,h)
 run=subprocess.run([java,'-cp',str(p/'java'),'com.example.adasrecorder.ConeDecoderCheck',str(path),str(w),str(h)],capture_output=True,text=True,check=True)
 actual=json.loads(run.stdout);assert len(actual)==len(reference),(name,len(actual),len(reference))
 error=float(np.max(np.abs(np.array(actual)-np.array(reference)))) if actual else 0
 assert error<1e-6,(name,error);results.append(dict(name=name,boxes=len(actual),maxAbsDifference=error))
 if name=='real':(p/'pc-decoded.json').write_text(json.dumps(reference,indent=2),encoding='utf-8')
for name,raw in [('nan',real.copy()),('shape',real[:-1])]:
 if name=='nan':raw[0,0]=np.nan
 path=p/(name+'.f32');raw.tofile(path);run=subprocess.run([java,'-cp',str(p/'java'),'com.example.adasrecorder.ConeDecoderCheck',str(path),'640','360'],capture_output=True,text=True)
 assert run.returncode!=0 and 'IllegalArgumentException' in run.stderr;results.append(dict(name=name,rejected=True))
(p/'cross-language.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(results))
