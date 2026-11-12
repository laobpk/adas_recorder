import json,sys,uuid,hashlib
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,'tools/replay');import perception
root=Path('..').resolve();out=Path('reports/20261101_lane_inventory');source=out/'results.json';rows=json.loads(source.read_text(encoding='utf-8'))
frames=[]
for row in rows:
 frame=dict(row['prediction'],laneShapeEvidence=row['shapeRelation']);frames.append(frame)
ident=str(uuid.uuid5(uuid.NAMESPACE_URL,'adas-175639-lane-inventory-20261101'))
job=dict(id=ident,sessionId='20261031_175639',createdAt=datetime.now(timezone.utc).isoformat(),status='complete',explicitSelectionOnly=True,readOnlyExperiment=True,
 displayName='新通勤车辆/道路/边界形状（56帧实验）',params=dict(start=30,seconds=1651,fps=1/30,threshold=.35,roiTop=.35,roiBottom=.88),
 imageSize=[1280,720],processedFrames=56,progress=1,sourceSignature=perception.signature(root/'20261031_175639'),
 laneShapePolicy='global-nine-row-v1; diagnostic colors only; preserve all polygons',roadContextPolicy={'version':'shared-road-v1','fillRule':'evenodd'},
 attentionPolicy={'version':'independent-image-road-v1'},experimentSourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
 analysisCoverage={'vehicles':'56 sampled frames','lanes':'56 sampled frames','road':'56 sampled frames','egoLane':'not_validated'})
target=perception.output_dir(root,job['sessionId']);perception.write_json(target/(ident+'.meta.json'),job);perception.write_json(target/(ident+'.json'),dict(job,frames=frames))
(out/'run.json').write_text(json.dumps(dict(id=ident),indent=2),encoding='utf-8');print(ident)
