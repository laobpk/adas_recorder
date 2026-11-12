"""Evaluate adjacent phone records in fixed Nov 6 windows."""
import json,csv
from pathlib import Path
from lane_row_candidates import candidates
from lane_candidate_temporal import compare
from audit_nov6_lane_timeline import WINDOWS
root=Path(__file__).resolve().parents[2];folder=root.parent/'20261106_073531'
with (folder/'camera_timestamps.csv').open() as f:origin=int(next(csv.DictReader(f))['sensor_timestamp_ns'])
records=[r for r in map(json.loads,(folder/'perception.jsonl').read_text().splitlines()) if 'vehicleBoxes' in r];results={}
for name,(start,end) in WINDOWS.items():
 frames=[]
 for r in records:
  t=(r['sensorTimestampNs']-origin)/1e9
  if start<=t<=end:
   lines=candidates(r)['candidates'];agreement=compare(frames[-1]['candidates'],lines,t-frames[-1]['source']) if frames else None
   frames.append(dict(source=t,candidates=lines,agreement=agreement))
 pairs=[f['agreement'] for f in frames if f['agreement'] is not None]
 summary=dict(frames=len(frames),framesWithCandidates=sum(bool(f['candidates']) for f in frames),adjacentPairs=len(pairs),pairsWithUniqueAgreement=sum(bool(p['matches']) for p in pairs),pairsWithAmbiguity=sum(bool(p.get('ambiguousEdges')) for p in pairs))
 results[name]=dict(summary=summary,frames=frames);print(name,summary)
out=root/'reports/20261106_commute/lane-temporal';out.mkdir(exist_ok=True)
(out/'results.json').write_text(json.dumps(dict(scope='Fixed-window adjacent geometric agreement, not boundary accuracy or lane identity. No old candidate propagation.',windows=results),indent=2),encoding='utf-8')
