"""Inspect saved lane row segments without inventing an ego corridor."""
import json,csv,hashlib
from pathlib import Path
import av
from PIL import Image,ImageDraw
s=Path('../20261106_073531');out=Path('reports/20261106_commute/lane-review');out.mkdir(exist_ok=True)
origin=int(next(csv.DictReader((s/'camera_timestamps.csv').open()))['sensor_timestamp_ns']);rows=[json.loads(l) for l in (s/'perception.jsonl').read_text(encoding='utf-8').splitlines()];records=[];tiles=[]
with av.open(str(s/'camera.mp4')) as video:
 stream=video.streams.video[0]
 for target in (208,210,212,335,337,339):
  r=min(rows,key=lambda x:abs((x['sensorTimestampNs']-origin)/1e9-target));t=(r['sensorTimestampNs']-origin)/1e9;video.seek(int(max(0,t-.1)/float(stream.time_base)),stream=stream,backward=True);best=None;delta=1e9
  for frame in video.decode(stream):
   pts=float(frame.pts*stream.time_base)
   if abs(pts-t)<delta:best=frame;delta=abs(pts-t)
   if pts>t+.07:break
  image=best.to_image();image.save(out/f'{target}-raw.png');w,h=image.size;draw=ImageDraw.Draw(image)
  for row in r.get('laneRows',[]):
   y=row['y']*h
   for x1,x2 in row['runs']:draw.line((x1*w,y,x2*w,y),fill='cyan',width=4)
  draw.text((15,15),f'request {target}s | source {t:.3f}s | pts error {delta*1000:.3f}ms | lane candidates',fill='yellow',stroke_fill='black',stroke_width=2);image.save(out/f'{target}-overlay.png');tiles.append(image.resize((640,360)))
  records.append({'requested':target,'sourceSeconds':t,'videoSeconds':float(best.pts*stream.time_base),'ptsErrorMs':delta*1000,'laneRows':r.get('laneRows'),'sensorTimestampNs':r['sensorTimestampNs'],'rgbSha256':hashlib.sha256(best.to_ndarray(format='rgb24').tobytes()).hexdigest()})
sheet=Image.new('RGB',(1280,1080))
for i,tile in enumerate(tiles):sheet.paste(tile,((i%2)*640,(i//2)*360))
sheet.save(out/'overview.jpg');(out/'records.json').write_text(json.dumps(records,indent=2),encoding='utf-8');print('max PTS error ms',max(r['ptsErrorMs'] for r in records))
