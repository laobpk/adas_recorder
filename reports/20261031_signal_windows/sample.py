from pathlib import Path
import av,json
from PIL import Image,ImageDraw
root=Path('../20261031_175639');out=Path('reports/20261031_signal_windows');rows=[]
with av.open(str(root/'camera.mp4')) as c:
 st=c.streams.video[0];zero=float((st.start_time or 0)*st.time_base)
 for t in [t for a,b in [(200,250),(350,400),(440,490)] for t in range(a,b+1,2)]:
  c.seek(int((t+zero)/float(st.time_base)),stream=st,backward=True)
  f=next(f for f in c.decode(video=0) if float(f.pts*f.time_base)-zero>=t)
  im=f.to_image();name=f'frame-{t:04}.jpg';im.save(out/name,quality=90);rows.append(dict(requested=t,time=float(f.pts*f.time_base)-zero,file=name))
for page in range((len(rows)+15)//16):
 sheet=Image.new('RGB',(1280,800),'white');draw=ImageDraw.Draw(sheet)
 for i,r in enumerate(rows[page*16:(page+1)*16]):
  im=Image.open(out/r['file']);im.thumbnail((320,180));x=i%4*320;y=i//4*200;sheet.paste(im,(x,y));draw.text((x+4,y+182),str(r['time']),fill='black')
 sheet.save(out/f'overview-{page}.jpg')
(out/'frames.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print('sampled',len(rows))
