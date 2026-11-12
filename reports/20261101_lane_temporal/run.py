import sys,json,uuid,hashlib
from pathlib import Path
from datetime import datetime,timezone
import av
sys.path.insert(0,'tools/replay')
import perception
from shared_perception import CombinedEngine
from segmentation_stability import compare
from lane_relation import describe as shapes
from attention_evidence import describe as attention
out=Path('reports/20261101_lane_temporal');out.mkdir(exist_ok=True,parents=True)
root=Path('..').resolve();sid='20261031_175639';engine=CombinedEngine();runs=[]
signature=perception.signature(root/sid)
for start in [450,690]:
 ident=str(uuid.uuid5(uuid.NAMESPACE_URL,f'adas-lane-temporal-20261101-{start}'))
 params=dict(start=start,seconds=30,fps=5,threshold=.35,roiTop=.35,roiBottom=.88)
 frames=[];previous=None
 with av.open(str(root/sid/'camera.mp4')) as c:
  st=c.streams.video[0];zero=float((st.start_time or 0)*st.time_base);c.seek(int((start+zero)/st.time_base),stream=st,backward=True);index=0
  for frame in c.decode(video=0):
   t=float(frame.pts*frame.time_base)-zero
   if t>=start+30:break
   if t+1e-5<start+index/5:continue
   rgb=frame.to_ndarray(format='rgb24');pred=engine.infer(rgb,params);pred['time']=t;mask=pred.pop('_roadMask')
   selection=dict(status='observed',sourceTime=t,frame=pred)
   pred['attentionEvidence']=attention(selection,dict(time=t,data=mask))
   pred['laneShapeEvidence']=shapes(selection,shape_gate=True)
   pred['segmentationStability']=compare(previous,pred)
   pred['sourceRgbSha256']=hashlib.sha256(rgb.tobytes()).hexdigest()
   frames.append(pred);previous=pred;index+=1
   if index%25==0:print(start,index,flush=True)
 assert len(frames)==150 and perception.signature(root/sid)==signature
 job=dict(id=ident,sessionId=sid,createdAt=datetime.now(timezone.utc).isoformat(),status='complete',params=params,
  imageSize=[1280,720],coordinateSpace='normalized_image',processedFrames=len(frames),progress=1,
  displayName=f'新通勤连续道路 {start}秒（实验）',sourceSignature=signature,explicitSelectionOnly=True,readOnlyExperiment=True,
  laneShapePolicy='global-nine-row-v1; diagnostic only',roadContextPolicy={'version':'shared-road-v1','fillRule':'evenodd'},
  attentionPolicy={'version':2,'maxAgeSeconds':.3,'selection':'past_only'},segmentationStabilityPolicy={'version':1,'maxGapSeconds':.35,'motionCompensated':False},
  analysisCoverage={'vehicles':'150 samples at 5 fps','lanes':'150 samples at 5 fps','road':'150 samples at 5 fps','egoLane':'not_validated'})
 target=perception.output_dir(root,sid);perception.write_json(target/(ident+'.meta.json'),job);perception.write_json(target/(ident+'.json'),dict(job,frames=frames))
 (out/f'{start}.json').write_text(json.dumps(dict(job,frames=frames),ensure_ascii=False),encoding='utf-8')
 runs.append(dict(start=start,id=ident,frames=len(frames)));(out/'runs.json').write_text(json.dumps(runs,indent=2),encoding='utf-8')
 print('done',start,ident,flush=True)
