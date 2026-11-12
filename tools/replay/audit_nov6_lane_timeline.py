"""Temporal presence audit; does not infer ego lane or fill missing observations."""
import csv,json,statistics
from pathlib import Path
from lane_log import parse
ROOT=Path(__file__).resolve().parents[2]
WINDOWS={'left_touch':(200,220),'right_touch':(327,347),'red_lights':(356,404),'left_construction':(997,1099),'right_construction':(1735,1750)}
def audit():
 folder=ROOT.parent/'20261106_073531'
 with (folder/'camera_timestamps.csv').open() as f: origin=int(next(csv.DictReader(f))['sensor_timestamp_ns'])
 rows=[]
 for line in (folder/'perception.jsonl').read_text(encoding='utf-8').splitlines():
  record=json.loads(line)
  if 'vehicleBoxes' not in record:continue
  p=parse(record);t=(record['sensorTimestampNs']-origin)/1e9
  if rows and t<=rows[-1]['sourceSeconds']:raise ValueError('Non-increasing source timestamp')
  # Broad runs and center crossings are diagnostics only, never a deletion rule.
  rows.append(dict(sourceSeconds=t,status='missing' if not p['present'] else 'empty' if p['empty'] else 'nonempty',
                   rows=len(p['rows']),runs=p['runs'],wideRuns=sum(b-a>.08 for row in p['rows'] for a,b in row['runs']),
                   centerCrossingRuns=sum(a<=.5<=b for row in p['rows'] for a,b in row['runs'])))
 segments=[];current=None
 for row in rows:
  if row['status']=='empty':
   if current is None:current=dict(firstSource=row['sourceSeconds'],lastSource=row['sourceSeconds'],samples=0)
   current['lastSource']=row['sourceSeconds'];current['samples']+=1
  elif current is not None:segments.append(current);current=None
 if current:segments.append(current)
 for seg in segments:seg['observedSpanSeconds']=seg['lastSource']-seg['firstSource']
 summary={}
 for name,(start,end) in {'full':(-1,1e9),**WINDOWS}.items():
  part=[r for r in rows if start<=r['sourceSeconds']<=end];gaps=[b['sourceSeconds']-a['sourceSeconds'] for a,b in zip(part,part[1:])]
  summary[name]=dict(requestedRange=[start,end],samples=len(part),empty=sum(r['status']=='empty' for r in part),missing=sum(r['status']=='missing' for r in part),
                    medianSourceInterval=statistics.median(gaps) if gaps else None,maxSourceInterval=max(gaps,default=None),
                    framesWithWideRuns=sum(r['wideRuns']>0 for r in part),framesWithCenterCrossing=sum(r['centerCrossingRuns']>0 for r in part))
 out=ROOT/'reports/20261106_commute/lane-timeline';out.mkdir(exist_ok=True)
 report=dict(scope='Source time relative to first camera timestamp. Presence and sampled topology only; no accuracy, ego-lane or interpolation claim. Empty spans cover observed sample endpoints, not continuous ground truth.',summary=summary,emptySegments=segments,frames=rows)
 (out/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(summary,indent=2))
if __name__=='__main__':audit()
