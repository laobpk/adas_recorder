"""COCO traffic-light detector overlap with mobile cone candidates; no filtering."""
import json,hashlib
from pathlib import Path
import av
from perception import Engine
s=Path('../20261106_073531');source=json.loads(Path('reports/20261106_commute/cone-road-evidence/results.json').read_text(encoding='utf-8'));out=Path('reports/20261106_commute/cone-light-evidence');out.mkdir(exist_ok=True);engine=Engine();results=[]
with av.open(str(s/'camera.mp4')) as c:
 st=c.streams.video[0]
 for i,r in enumerate(source['frames']):
  t=r['source'];c.seek(int(max(0,t-.1)/float(st.time_base)),stream=st,backward=True);best=None;delta=1e9
  for frame in c.decode(st):
   d=abs(float(frame.pts*st.time_base)-t)
   if d<delta:best=frame;delta=d
   if float(frame.pts*st.time_base)>t+.07:break
  rgb=best.to_ndarray(format='rgb24');assert hashlib.sha256(rgb.tobytes()).hexdigest()==r['rgbSha256']
  lights=[x for x in engine.infer_objects(rgb,.35) if x['classId']==9];items=[]
  for item in r['items']:
   a=item['box'];area=(a[2]-a[0])*(a[3]-a[1]);coverage=[]
   for light in lights:
    b=light['box'];coverage.append(max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))/area)
   items.append({'box':a,'maxLightCoverage':max(coverage,default=0),'decision':'retain_candidate'})
  results.append({'source':t,'group':r['group'],'lights':lights,'items':items,'rgbSha256':r['rgbSha256']})
  if i%20==0:print(i,flush=True)
summary={}
for group in sorted(set(r['group'] for r in results)):
 items=[b for r in results if r['group']==group for b in r['items']];summary[group]={'boxes':len(items),'lightCoverageAtLeastHalf':sum(b['maxLightCoverage']>=.5 for b in items),'anyLightCoverage':sum(b['maxLightCoverage']>0 for b in items)}
(out/'results.json').write_text(json.dumps({'modelSha256':engine.model_info,'threshold':.35,'scope':'YOLOX COCO light boxes; model conflict evidence not truth or clearance','summary':summary,'frames':results},indent=2),encoding='utf-8');print(json.dumps(summary))
