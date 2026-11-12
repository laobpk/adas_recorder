import sys,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,'tools/replay');from perception import Engine
p=Path('reports/20261031_signal_windows');e=Engine();out=[]
for r in json.loads((p/'frames.json').read_text()):
 im=Image.open(p/r['file']);w,h=im.size;region=(int(w*.25),int(h*.08),int(w*.8),int(h*.48));crop=im.crop(region);obs=e.infer_objects(np.asarray(crop),.25)
 for o in obs:
  if o['classId']!=9:continue
  b=o['box'];box=[(region[0]+b[0]*crop.width)/w,(region[1]+b[1]*crop.height)/h,(region[0]+b[2]*crop.width)/w,(region[1]+b[3]*crop.height)/h];out.append(dict(time=r['time'],file=r['file'],box=box,score=o['score']))
(p/'roi_candidates.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
for page in range((len(out)+23)//24):
 sheet=Image.new('RGB',(1200,800),'white');d=ImageDraw.Draw(sheet)
 for i,r in enumerate(out[page*24:(page+1)*24]):
  im=Image.open(p/r['file']);w,h=im.size;b=r['box'];im=im.crop((max(0,int(b[0]*w)-12),max(0,int(b[1]*h)-12),min(w,int(b[2]*w)+12),min(h,int(b[3]*h)+12)));im.thumbnail((190,160));x=i%6*200;y=i//6*200;sheet.paste(im,(x,y));d.text((x,y+163),f"#{page*24+i} {r['time']:.1f}s {r['score']}",fill='black')
 sheet.save(p/f'roi-{page}.jpg')
print('roi candidates',len(out))
