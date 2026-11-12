import argparse,json
from pathlib import Path
import av,numpy as np
p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args();rows=[]
for folder in sorted(a.directory.glob('phone-smoke-*')):
 try:
  with av.open(str(folder/'camera.mp4')) as c:pts=[float(f.pts*f.time_base) for f in c.decode(video=0)]
  delta=np.diff(pts);records=[json.loads(s) for s in (folder/'perception.jsonl').read_text().splitlines()] if (folder/'perception.jsonl').exists() else []
  valid=[x for x in records if 'completedNs' in x]
  row=dict(case=folder.name,frames=len(pts),durationSeconds=pts[-1]-pts[0],maxFrameGapSeconds=float(max(delta)),p95FrameGapSeconds=float(np.percentile(delta,95)),analysisFrames=len(valid),errors=[r for r in records if 'error' in r])
  if valid:row.update(pipelineP50Ms=float(np.median([r['pipelineMs'] for r in valid])),pipelineP95Ms=float(np.percentile([r['pipelineMs'] for r in valid],95)),analysisCompletionSpanSeconds=(valid[-1]['completedNs']-valid[0]['completedNs'])/1e9)
 except Exception as e:row=dict(case=folder.name,error=str(e))
 rows.append(row)
(a.directory/'summary.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print(json.dumps(rows,indent=2))
