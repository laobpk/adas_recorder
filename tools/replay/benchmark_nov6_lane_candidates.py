"""PC-only sparse candidate cost across today's recorded rows; not mobile timing."""
import json,time,statistics,platform
from pathlib import Path
from lane_row_candidates import candidates
root=Path(__file__).resolve().parents[2];records=[r for r in map(json.loads,(root.parent/'20261106_073531/perception.jsonl').read_text().splitlines()) if 'vehicleBoxes' in r]
frames=[]
for i,r in enumerate(records):
 start=time.perf_counter();result=candidates(r);ms=(time.perf_counter()-start)*1000
 frames.append(dict(sensorTimestampNs=r['sensorTimestampNs'],milliseconds=ms,inputRuns=sum(len(row['runs']) for row in r.get('laneRows',[])),candidateCount=len(result['candidates'])))
 if i%1000==0:print(i,flush=True)
times=sorted(f['milliseconds'] for f in frames)
summary=dict(frames=len(frames),medianMs=statistics.median(times),p95Ms=times[int(.95*(len(times)-1))],maxMs=max(times),maxRuns=max(f['inputRuns'] for f in frames),maxCandidates=max(f['candidateCount'] for f in frames),framesWithCandidates=sum(f['candidateCount']>0 for f in frames),python=platform.python_version(),platform=platform.platform())
out=root/'reports/20261106_commute/lane-candidate-cost';out.mkdir(exist_ok=True)
(out/'results.json').write_text(json.dumps(dict(scope='PC wall-clock single pass including candidate topology; excludes model inference, not phone performance or accuracy',summary=summary,frames=frames),indent=2),encoding='utf-8');print(json.dumps(summary))
