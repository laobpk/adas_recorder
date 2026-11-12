"""Summarize phone smoke artifacts including decoded frame continuity."""
import json, statistics, pathlib, sys
import av
folder=pathlib.Path(sys.argv[1])
rows=[json.loads(s) for s in (folder/'perception.jsonl').read_text(encoding='utf-8').splitlines()]
valid=[r for r in rows if 'error' not in r]
result={'folder':str(folder),'records':len(valid),'errors':len(rows)-len(valid)}
for key in ('inputAllocationMs','colorConversionMs','previewPreparationMs','prepareThreadCpuMs','preprocessMs','inferenceAndDecodeMs','pipelineMs'):
 values=[r[key] for r in valid if key in r]
 if values: result[key]={'median':statistics.median(values),'max':max(values)}
result['completionHz']=(len(valid)-1)/((valid[-1]['completedNs']-valid[0]['completedNs'])/1e9) if len(valid)>1 else None
with av.open(str(folder/'camera.mp4')) as container:
 pts=[float(f.pts*f.time_base) for f in container.decode(video=0)]
gaps=[b-a for a,b in zip(pts,pts[1:])]
result['video']={'frames':len(pts),'spanSeconds':pts[-1]-pts[0],'maxGapSeconds':max(gaps),'gapsOver200ms':sum(g>.200001 for g in gaps)}
print(json.dumps(result,ensure_ascii=False,indent=2))
(folder/'timing-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
