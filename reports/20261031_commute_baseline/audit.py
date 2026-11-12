import json,csv,collections
from pathlib import Path
import numpy as np,av
root=Path('../../20261031_175639') if False else Path('../20261031_175639')
out=Path('reports/20261031_commute_baseline')
m=json.loads((root/'session.json').read_text(encoding='utf-8'));origin=m['startedElapsedNs'];duration=(m['events'][-1]['elapsedNs']-origin)/1e9
read=lambda name:list(csv.DictReader((root/name).open(encoding='utf-8')))
h=read('health.csv');gps=read('gps.csv');cam=read('camera_timestamps.csv');p=[json.loads(l) for l in (root/'perception.jsonl').read_text(encoding='utf-8').splitlines()];valid=[r for r in p if 'completedNs'in r]
stat=lambda a:dict(min=float(np.min(a)),median=float(np.median(a)),p95=float(np.percentile(a,95)),max=float(np.max(a)))
gt=np.array([int(r['location_elapsed_ns'] or r['elapsed_ns']) for r in gps]);ct=np.array([int(r['sensor_timestamp_ns']) for r in cam]);pt=np.array([r['completedNs'] for r in valid]);temps=[float(r['battery_temp_c'])for r in h]
summary=dict(durationSeconds=duration,healthRows=len(h),batteryStart=h[0]['battery_pct'],batteryEnd=h[-1]['battery_pct'],tempStart=temps[0],tempEnd=temps[-1],tempStats=stat(temps),thermalStates=dict(collections.Counter(r['thermal_status'] for r in h)),charging=dict(collections.Counter(r['charging'] for r in h)),analysisRecords=len(valid),errors=[r for r in p if 'error'in r],hasBoxes=any('vehicleBoxes'in r for r in valid),pipelineMs=stat([r['pipelineMs']for r in valid]),analysisGapSeconds=stat(np.diff(pt)/1e9),analysisFirstSeconds=(pt[0]-origin)/1e9,analysisLastSeconds=(pt[-1]-origin)/1e9,gpsCount=len(gps),gpsFirstSeconds=(gt[0]-origin)/1e9,gpsLastSeconds=(gt[-1]-origin)/1e9,gpsGaps=[dict(start=float((gt[i]-origin)/1e9),seconds=float(d/1e9))for i,d in enumerate(np.diff(gt))if d>3e9],cameraRows=len(cam),cameraGapSeconds=stat(np.diff(ct)/1e9),bins=[])
for start in range(0,int(duration),300):
 hs=[r for r in h if start<=(int(r['elapsed_ns'])-origin)/1e9<start+300];ps=[r for r in valid if start<=(r['completedNs']-origin)/1e9<start+300]
 summary['bins'].append(dict(start=start,end=min(start+300,duration),tempStart=float(hs[0]['battery_temp_c']),tempEnd=float(hs[-1]['battery_temp_c']),tempMax=max(float(r['battery_temp_c'])for r in hs),analysisCount=len(ps),pipelineMs=stat([r['pipelineMs']for r in ps]) if ps else None))
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(json.dumps(summary,indent=2),flush=True)
pts=[]
with av.open(str(root/'camera.mp4')) as c:
 for f in c.decode(video=0):pts.append(float(f.pts*f.time_base))
d=np.diff(pts);summary['decodedVideo']=dict(frames=len(pts),spanSeconds=pts[-1]-pts[0],gapSeconds=stat(d),gapsOver200Ms=[dict(at=pts[i],seconds=float(v))for i,v in enumerate(d)if v>.2])
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print('DECODE',json.dumps(summary['decodedVideo']),flush=True)
