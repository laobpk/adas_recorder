import csv
import json
import re
from pathlib import Path
import av
import numpy as np

root = Path(__file__).resolve().parent
session = root / '20261031_133451'
meta = json.loads((session/'session.json').read_text(encoding='utf-8'))
with av.open(str(session/'camera.mp4')) as c:
    pts = np.array([float(f.pts*f.time_base) for f in c.decode(video=0)])
with (session/'camera_timestamps.csv').open(encoding='utf-8') as f:
    camera = list(csv.DictReader(f))
origin = int(camera[0]['sensor_timestamp_ns'])/1e9
changes = []
last = None
for line in (root/'transitions.jsonl').read_text(encoding='utf-8-sig').splitlines():
    row = json.loads(line)
    state = re.search("name='([^']+)'", row['state']).group(1)
    if state != last:
        changes.append(dict(state=state, videoSecondsBracket=[float(row[k].split()[0])-origin for k in ('before','after')]))
        last = state
d = np.diff(pts)
result = dict(session=meta['id'], status=meta['status'], frames=len(pts),
    spanSeconds=float(pts[-1]-pts[0]), maxGapMs=float(d.max()*1000),
    p95GapMs=float(np.percentile(d,95)*1000),
    gapsOver100Ms=[dict(at=float(pts[i]),gapMs=float(v*1000)) for i,v in enumerate(d) if v>.1],
    observedStateChanges=changes, perceptionFileExists=(session/'perception.jsonl').exists())
(root/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
