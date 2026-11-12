"""Same-frame road-mask evidence for recorded cone candidates; retain all boxes."""
import json,csv,hashlib
from pathlib import Path
import av,onnxruntime as ort,numpy as np
from perception import letterbox
from road_context import contact
from PIL import Image,ImageDraw
s=Path('../20261106_073531');out=Path('reports/20261106_commute/cone-road-evidence');out.mkdir(exist_ok=True)
o=int(next(csv.DictReader((s/'camera_timestamps.csv').open()))['sensor_timestamp_ns']);rows=[json.loads(l) for l in (s/'cone-candidates.jsonl').read_text(encoding='utf-8').splitlines()];rows=[r for r in rows if r.get('boxes')]
model=Path('tools/replay/models/yolop-640.onnx');opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1;engine=ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider']);results=[]
with av.open(str(s/'camera.mp4')) as c:
 st=c.streams.video[0]
 for index,r in enumerate(rows):
  t=(r['sensorTimestampNs']-o)/1e9;c.seek(int(max(0,t-.1)/float(st.time_base)),stream=st,backward=True);best=None;delta=1e9
  for frame in c.decode(st):
   pts=float(frame.pts*st.time_base)
   if abs(pts-t)<delta:best=frame;delta=abs(pts-t)
   if pts>t+.07:break
  if delta>.001:raise ValueError('source alignment')
  rgb=best.to_ndarray(format='rgb24');im,transform=letterbox(rgb,True);x=(im/255-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32);raw=engine.run(['drive_area_seg'],{engine.get_inputs()[0].name:np.ascontiguousarray(x.transpose(2,0,1)[None])})[0];_,left,top,w,h=transform;mask=(raw[0,1,top:top+h,left:left+w]>raw[0,0,top:top+h,left:left+w]).astype(np.uint8)
  group='red_light_window' if 356<=t<=404 else 'left_construction' if 997<=t<=1099 else 'right_construction' if 1740<=t<=1744 else 'other_unlabelled'
  items=[dict(box=b,road=contact(mask,b[:4]),decision='retain_candidate') for b in r['boxes']];results.append(dict(source=t,group=group,ptsErrorMs=delta*1000,rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(),items=items))
  if index%10==0:print(index,len(rows),flush=True)
summary={}
for group in sorted(set(r['group'] for r in results)):
 items=[b for r in results if r['group']==group for b in r['items']];summary[group]={'boxes':len(items),'roadFractionAtLeastHalf':sum(b['road']['maskFraction']>=.5 for b in items),'noMaskOverlap':sum(b['road']['maskFraction']==0 for b in items)}
(out/'results.json').write_text(json.dumps({'modelSha256':hashlib.sha256(model.read_bytes()).hexdigest(),'scope':'PC road mask on same recorded source frames; not phone mask or clearance; window groups are context not per-box truth','summary':summary,'frames':results},indent=2),encoding='utf-8');print(json.dumps(summary))
