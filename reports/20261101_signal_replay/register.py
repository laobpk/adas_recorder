import json,sys,uuid,hashlib
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,'tools/replay');import perception
root=Path('..').resolve();sid='20261031_175639';out=Path('reports/20261101_signal_replay');manifest=[]
sources=[('dedicated','专用灯体检测（实验）',Path('reports/20261101_signal_detector/detections.json')),('baseline','通用检测灯候选（对照）',Path('reports/20261031_signal_windows/detections.json'))]
for method,title,path in sources:
 rows=json.loads(path.read_text(encoding='utf-8'))
 for start,end in [(200,250),(350,400),(440,490)]:
  frames=[]
  for row in rows:
   if not start<=row['time']<end+1:continue
   objects=[]
   for o in row['objects']:
    if method=='baseline' and o['classId']!=9:continue
    if method=='dedicated' and o['classId'] not in [1,2]:continue
    objects.append(dict(o,classId=9,label='交通灯候选',sourceClassId=o['classId'],detectorBranch=method,signalState='unknown',applicability='unknown'))
   frames.append(dict(time=row['time'],objects=objects,lanes=[],lanePixelFraction=None))
  assert len(frames)==26
  ident=str(uuid.uuid5(uuid.NAMESPACE_URL,f'adas-175639-signal-{method}-{start}-20261101'))
  job=dict(id=ident,sessionId=sid,createdAt=datetime.now(timezone.utc).isoformat(),status='complete',displayName=title,explicitSelectionOnly=True,readOnlyExperiment=True,params=dict(start=start,seconds=end-start+1,fps=.5,threshold=.35 if method=='dedicated' else .25,roiTop=.35,roiBottom=.88),processedFrames=len(frames),progress=1,sourceSignature=perception.signature(root/sid),imageSize=[1280,720],coordinateSpace='normalized_image',model=title,experimentSourceSha256=hashlib.sha256(path.read_bytes()).hexdigest(),analysisCoverage={'trafficLightCandidates':'26 sampled frames; 2 second spacing','trafficLightState':'not_validated','vehicles':'not_run','lanes':'not_run'},objectCount=sum(len(f['objects'])for f in frames))
  target=perception.output_dir(root,sid);perception.write_json(target/(ident+'.meta.json'),job);perception.write_json(target/(ident+'.json'),dict(job,frames=frames));manifest.append(dict(method=method,start=start,end=end,id=ident))
(out/'runs.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8');print(manifest)
