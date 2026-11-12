import json
from pathlib import Path
import av
import numpy as np

root = Path(__file__).resolve().parent
session = root / '20261031_132716'
meta = json.loads((session / 'session.json').read_text(encoding='utf-8'))
with av.open(str(session / 'camera.mp4')) as container:
    pts = np.array([float(f.pts * f.time_base) for f in container.decode(video=0)])
records = [json.loads(s) for s in (session / 'perception.jsonl').read_text(encoding='utf-8').splitlines()]
valid = [r for r in records if 'completedNs' in r]
delta = np.diff(pts)
summary = dict(session=meta['id'], status=meta['status'], frames=len(pts),
    videoSpanSeconds=float(pts[-1]-pts[0]), maxVideoGapMs=float(delta.max()*1000),
    p95VideoGapMs=float(np.percentile(delta,95)*1000),
    gapsOver100Ms=[dict(atVideoSeconds=float(pts[i]),gapMs=float(d*1000)) for i,d in enumerate(delta) if d>.1],
    analysisFrames=len(valid), errors=[r for r in records if 'error' in r],
    pipelineP50Ms=float(np.median([r['pipelineMs'] for r in valid])),
    pipelineP95Ms=float(np.percentile([r['pipelineMs'] for r in valid],95)),
    maxAnalysisCompletionGapSeconds=float(np.diff([r['completedNs'] for r in valid]).max()/1e9),
    analysisSpanSeconds=(valid[-1]['completedNs']-valid[0]['completedNs'])/1e9)
(root/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
