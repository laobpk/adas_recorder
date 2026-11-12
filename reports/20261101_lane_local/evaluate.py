import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,'tools/replay')
from lane_local_support import describe
from lane_relation import describe as global_relation
out=Path('reports/20261101_lane_local');out.mkdir(exist_ok=True,parents=True)
sources={}
for name in ['day','night','occlusion']:
 old=json.loads(Path('reports/20261028_lane_shape',name+'.json').read_text(encoding='utf-8'))
 paths=list(Path('../.adas-analysis/perception').glob('*/'+old['parentRunId']+'.json'));assert len(paths)==1
 sources[name]=paths[0]
sources['new_commute']=Path('reports/20261101_lane_inventory/results.json')
summary=[]
for name,path in sources.items():
 data=json.loads(path.read_text(encoding='utf-8'));frames=[r['prediction'] for r in data] if isinstance(data,list) else data['frames'];results=[];counts=dict(scene=name,frames=len(frames),observations=0,localSupported=0,globalSupported=0,localOnly=0,globalOnly=0)
 for f in frames:
  sel=dict(status='observed',sourceTime=f['time'],frame=f)
  local=describe(sel);glob=global_relation(sel,shape_gate=True)
  for a,b in zip(local['items'],glob['items']):
   x=a['status']=='supported';y=b['relation']!='unknown';counts['observations']+=1;counts['localSupported']+=x;counts['globalSupported']+=y;counts['localOnly']+=x and not y;counts['globalOnly']+=y and not x
  results.append(dict(time=f['time'],local=local,globalEvidence=glob))
 (out/(name+'.json')).write_text(json.dumps(dict(source=str(path),sourceSha256=hashlib.sha256(path.read_bytes()).hexdigest(),frames=results),ensure_ascii=False),encoding='utf-8')
 summary.append(counts)
 if name=='night':
  target=min(results,key=lambda r:abs(r['time']-1815.0629));print('arrow case',target['time'],target['local']['items'][0]['status'],[(x['polygonId'],x['reasons'])for x in target['local']['items'][0].get('sides',[])])
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(summary)
