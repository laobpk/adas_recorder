import json,math
from pathlib import Path
import av
from PIL import Image,ImageDraw
root=Path.cwd().parent;out=Path('reports/20261030_signal_inventory');rows=json.loads((out/'candidates.json').read_text(encoding='utf-8'))['candidates']
groups={}
for r in rows:groups.setdefault((r['session'],int(r['time']//10)),[]).append(r)
selected=[]
for key,rs in groups.items():
 chosen=[]
 for r in sorted(rs,key=lambda r:-r['score']):
  cx=(r['box'][0]+r['box'][2])/2
  if all(abs(cx-(x['box'][0]+x['box'][2])/2)>.04 for x in chosen):chosen.append(r)
  if len(chosen)==3:break
 selected+=chosen
print('groups',len(groups),'samples',len(selected))
records=[]
for i,r in enumerate(selected):
 try:
  with av.open(str(root/r['session']/'camera.mp4')) as c:
   st=c.streams.video[0];zero=float((st.start_time or 0)*st.time_base);c.seek(int((r['time']+zero)/st.time_base),stream=st,backward=True)
   f=next(f for f in c.decode(video=0) if f.pts is not None and float(f.pts*f.time_base)-zero>=r['time']-1e-5)
   t=float(f.pts*f.time_base)-zero
   if abs(t-r['time'])>.001:raise ValueError('frame mismatch')
   im=f.to_image();w,h=im.size;b=r['box'];pad=.015
   crop=im.crop((max(0,int((b[0]-pad)*w)),max(0,int((b[1]-pad)*h)),min(w,math.ceil((b[2]+pad)*w)),min(h,math.ceil((b[3]+pad)*h))))
   crop.save(out/f'candidate-{i:03}.png');r=dict(r,index=i,crop=f'candidate-{i:03}.png',decodedTime=t);records.append(r)
 except Exception as e:records.append(dict(r,index=i,error=str(e)))
for page in range(math.ceil(len(records)/24)):
 sheet=Image.new('RGB',(1000,900),'#eeeeee');draw=ImageDraw.Draw(sheet)
 for n,r in enumerate(records[page*24:(page+1)*24]):
  x=(n%6)*166;y=(n//6)*225
  if 'crop' in r:
   im=Image.open(out/r['crop']);im.thumbnail((156,165));sheet.paste(im,(x+(156-im.width)//2,y))
  draw.text((x+3,y+168),f"#{r['index']} {r['session'][4:]}\n{r['time']:.2f}s {r['score']:.2f}",fill='black')
 sheet.save(out/f'sheet-{page}.jpg')
(out/'sampled.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
