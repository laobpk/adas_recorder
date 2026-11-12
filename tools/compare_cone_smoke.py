"""Compare camera smoke runs; reports local branch timings, never accuracy."""
import json,statistics
from pathlib import Path
root=Path('reports/20261104_cone_integration');results=[]
for name in ('disabled-60s','enabled-60s'):
 p=root/name;summary=json.loads((p/'timing-summary.json').read_text(encoding='utf-8'));vehicles=[json.loads(s) for s in (p/'perception.jsonl').read_text(encoding='utf-8').splitlines()];by_sensor={r['sensorTimestampNs']:r for r in vehicles};cones=[]
 if (p/'cone-candidates.jsonl').exists():cones=[json.loads(s) for s in (p/'cone-candidates.jsonl').read_text(encoding='utf-8').splitlines()]
 for i,r in enumerate(cones):
  assert 'error' not in r
  v=by_sensor[r['sensorTimestampNs']];assert r['receivedNs']==v['receivedNs'] and r['completedNs']>=v['completedNs']
  assert r['coordinateSpace']=='normalized_camera_yuv_unrotated'
  for b in r['boxes']:assert len(b)==5 and 0<=b[0]<b[2]<=1 and 0<=b[1]<b[3]<=1 and 0<=b[4]<=1
  if i:assert r['receivedNs']-cones[i-1]['receivedNs']>=3e9
 phases=[json.loads(s) for s in (p/'stop_trace.jsonl').read_text(encoding='utf-8').splitlines()];stop=(phases[-1]['elapsedNs']-phases[0]['elapsedNs'])/1e6
 results.append(dict(run=name,vehicleRecords=len(vehicles),vehicleMedianMs=summary['pipelineMs']['median'],video=summary['video'],coneRecords=len(cones),coneAdditionalMedianMs=statistics.median(r['inferenceAndPreparationMs'] for r in cones) if cones else None,coneTotalMedianMs=statistics.median(r['totalFromReceivedMs'] for r in cones) if cones else None,cameraStopTraceSpanMs=stop,scope='Sequential indoor 60s smoke runs; not full RecordingService stop or long commute validation'))
(root/'comparison-60s.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(results))
