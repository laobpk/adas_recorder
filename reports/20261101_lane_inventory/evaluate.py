"""Fixed 56-frame new-commute evaluation; no fitting or threshold search."""
import sys,json,hashlib
from pathlib import Path
import av,cv2,numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,'tools/replay')
from shared_perception import CombinedEngine
from lane_relation import describe
from attention_evidence import describe as attention

out=Path('reports/20261101_lane_inventory');out.mkdir(exist_ok=True,parents=True)
source=Path('reports/20261031_scene_inventory/frames.json')
samples=json.loads(source.read_text(encoding='utf-8'))
params=dict(threshold=.35,roiTop=.35,roiBottom=.88)
engine=CombinedEngine();rows=[]
with av.open('../20261031_175639/camera.mp4') as c:
 st=c.streams.video[0];zero=float((st.start_time or 0)*st.time_base)
 for sample in samples:
  t=sample['requested'];c.seek(int((t+zero)/float(st.time_base)),stream=st,backward=True)
  f=next(f for f in c.decode(video=0) if float(f.pts*f.time_base)-zero>=t)
  actual=float(f.pts*f.time_base)-zero
  assert abs(actual-sample['time'])<1e-8
  rgb=f.to_ndarray(format='rgb24');pred=engine.infer(rgb,params);mask=pred.pop('_roadMask');pred['time']=actual
  selection=dict(status='observed',sourceTime=actual,frame=pred)
  old=describe(selection);shape=describe(selection,shape_gate=True)
  pred['attentionEvidence']=attention(selection,dict(time=actual,data=mask))
  row=dict(requested=t,time=actual,rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(),prediction=pred,localRelation=old,shapeRelation=shape)
  rows.append(row)
  h,w=rgb.shape[:2];overlay=rgb.copy();full=cv2.resize(mask,(w,h),interpolation=cv2.INTER_NEAREST)>0
  overlay[full]=(overlay[full]*.78+np.array([30,170,80])*.22).astype(np.uint8)
  for i,p in enumerate(pred['lanes']):
   points=np.array([[int(x*w),int(y*h)] for x,y in p],dtype=np.int32)
   accepted=shape['polygonShapes'][i]['accepted']
   cv2.polylines(overlay,[points],True,(255,215,0) if accepted else (255,70,200),2)
   cv2.putText(overlay,str(i),tuple(points[0]),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),1)
  for obj in pred['objects']:
   a,b,d,e=obj['box'];cv2.rectangle(overlay,(int(a*w),int(b*h)),(int(d*w),int(e*h)),(0,180,255),2)
  Image.fromarray(overlay).save(out/f'frame-{t:04}.jpg',quality=92)
  print(t,len(pred['lanes']),sum(x['relation']!='unknown' for x in old['items']),sum(x['relation']!='unknown' for x in shape['items']),flush=True)
  (out/'results.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
for page in range((len(rows)+11)//12):
 sheet=Image.new('RGB',(1280,660),'white');draw=ImageDraw.Draw(sheet)
 for i,r in enumerate(rows[page*12:(page+1)*12]):
  im=Image.open(out/f"frame-{r['requested']:04}.jpg");im.thumbnail((320,180));x=i%4*320;y=i//4*220;sheet.paste(im,(x,y));draw.text((x+3,y+184),str(r['requested'])+'s',fill='black')
 sheet.save(out/f'overview-{page}.jpg',quality=90)
summary=dict(frames=len(rows),objects=sum(len(r['prediction']['objects'])for r in rows),polygons=sum(len(r['prediction']['lanes'])for r in rows),localRelations=sum(x['relation']!='unknown'for r in rows for x in r['localRelation']['items']),shapeRelations=sum(x['relation']!='unknown'for r in rows for x in r['shapeRelation']['items']),params=params,samplesSha256=hashlib.sha256(source.read_bytes()).hexdigest(),modelSha256=hashlib.sha256(Path('tools/replay/models/yolop-640.onnx').read_bytes()).hexdigest())
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(summary)
