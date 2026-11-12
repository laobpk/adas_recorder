"""Evaluate local boundary-pair availability for cones; not ego-lane assignment."""
import json,hashlib
from pathlib import Path
import av,numpy as np,onnxruntime as ort
from perception import letterbox
from road_context import polygons
from lane_relation import boundary_pair
from lane_row_candidates import candidates
from audit_nov6_dense_support import measure
import csv
root=Path(__file__).resolve().parents[2]
source=json.loads((root/'reports/20261106_commute/cone-road-evidence/results.json').read_text(encoding='utf-8'))
model=root/'tools/replay/models/yolop-640.onnx';opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
engine=ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider']);results=[]
folder=root.parent/'20261106_073531'
with (folder/'camera_timestamps.csv').open() as f: origin=int(next(csv.DictReader(f))['sensor_timestamp_ns'])
phone={r['sensorTimestampNs']:r for r in map(json.loads,(folder/'perception.jsonl').read_text().splitlines()) if 'vehicleBoxes' in r}
with av.open(str(root.parent/'20261106_073531/camera.mp4')) as c:
 st=c.streams.video[0]
 for index,r in enumerate(source['frames']):
  t=r['source'];c.seek(int(max(0,t-.1)/float(st.time_base)),stream=st,backward=True);best=None;delta=1e9
  for f in c.decode(st):
   pts=float(f.pts*st.time_base)
   if abs(pts-t)<delta:best=f;delta=abs(pts-t)
   if pts>t+.07:break
  rgb=best.to_ndarray(format='rgb24');assert hashlib.sha256(rgb.tobytes()).hexdigest()==r['rgbSha256']
  im,tr=letterbox(rgb,True);x=(im/255-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
  raw=engine.run(['lane_line_seg'],{engine.get_inputs()[0].name:np.ascontiguousarray(x.transpose(2,0,1)[None])})[0]
  _,left,top,w,h=tr;mask=(raw[0,1,top:top+h,left:left+w]>raw[0,0,top:top+h,left:left+w]).astype(np.uint8);rings=polygons(mask);items=[]
  for item in r['items']:
   a,b,cc,d=item['box'][:4];pairs=[boundary_pair(rings,y) for y in (d-.01,d,d+.01)];relation='unknown';pair=None
   if all(pairs) and all(p['polygonIds']==pairs[1]['polygonIds'] for p in pairs) and all(abs(p[k]-pairs[1][k])<=.04 for p in pairs for k in ('left','right')):
    pair=pairs[1];lo=a+.2*(cc-a);hi=cc-.2*(cc-a)
    relation='inside_pair' if lo>=pair['left'] and hi<=pair['right'] else 'left_of_pair' if hi<pair['left'] else 'right_of_pair' if lo>pair['right'] else 'crosses_boundary'
   items.append(dict(box=item['box'],relation=relation,pair=pair,egoLane='unknown',laneDistance='unknown'))
  stamp=origin+round(t*1e9)
  assert stamp in phone, 'Exact phone source required'
  fits=candidates(phone[stamp])['candidates']
  results.append(dict(source=t,group=r['group'],items=items,rgbSha256=r['rgbSha256'],sensorTimestampNs=stamp,candidates=[dict(line=line,denseSupport=measure(mask,line)) for line in fits]))
  if index%20==0: print(index,flush=True)
summary={}
for group in sorted({r['group'] for r in results}):
 items=[i for r in results if r['group']==group for i in r['items']];summary[group]={key:sum(i['relation']==key for i in items) for key in ['unknown','inside_pair','left_of_pair','right_of_pair','crosses_boundary']}
out=root/'reports/20261106_commute/cone-lane-candidate-evidence';out.mkdir(exist_ok=True)
(out/'results.json').write_text(json.dumps(dict(scope='PC same-source local pair around image center; not ego lane, lane count, clearance or mobile lane rows',modelSha256=hashlib.sha256(model.read_bytes()).hexdigest(),summary=summary,frames=results),indent=2),encoding='utf-8');print(json.dumps(summary))
for group in summary:
 frames=[r for r in results if r['group']==group];fits=[l for r in frames for l in r['candidates']]
 print(group,'frames',len(frames),'withFits',sum(bool(r['candidates']) for r in frames),'fits',len(fits),'supportBelowHalf',sum(l['denseSupport']['fraction']<.5 for l in fits))
