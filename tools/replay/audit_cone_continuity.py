"""Continuous local cone probes; observed persistence is not object truth."""
import argparse,hashlib,json,math
from pathlib import Path
import av
from PIL import Image,ImageDraw
from experiment_cones import ConeDetector

def main():
 ap=argparse.ArgumentParser();ap.add_argument('session',type=Path);ap.add_argument('--output',required=True,type=Path);a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 model=Path(__file__).parent/'models/coneslayer-experiment/coneslayer-simplified.onnx';engine=ConeDetector(model);windows=[('bus_tail_lights',1721,1731),('construction',2186,2196),('vehicle_edge',3146,3156)];results=[]
 with av.open(str(a.session/'camera.mp4')) as c:
  stream=c.streams.video[0]
  for name,start,end in windows:
   c.seek(int(start/float(stream.time_base)),stream=stream,backward=True);target=float(start);rows=[];tiles=[]
   for frame in c.decode(stream):
    t=float(frame.pts*stream.time_base)
    if t<target:continue
    if t>=end:break
    rgb=frame.to_ndarray(format='rgb24');objects=engine.infer(rgb);index=len(rows);rows.append({'requested':target,'time':t,'rgbSha256':hashlib.sha256(rgb.tobytes()).hexdigest(),'objects':objects})
    image=Image.fromarray(rgb).resize((640,360));draw=ImageDraw.Draw(image)
    for obj in objects:
     box=obj['box'];xy=[box[0]*640,box[1]*360,box[2]*640,box[3]*360];draw.rectangle(xy,outline='orange',width=2);draw.text((xy[0],xy[1]),f"{obj['score']:.2f}",fill='yellow',stroke_fill='black',stroke_width=1)
    draw.rectangle((0,0,640,20),fill='black');draw.text((3,3),f'{name} {t:.3f}s / {len(objects)} candidates',fill='white')
    image.save(a.output/f'{name}-{index:03d}.jpg')
    if index%3==0:tiles.append(image)
    target=start+len(rows)/3
   longest=run=0
   for row in rows:
    run=run+1 if row['objects'] else 0;longest=max(longest,run)
   result={'name':name,'start':start,'end':end,'requestedHz':3,'samples':len(rows),'nonemptySamples':sum(bool(r['objects']) for r in rows),'maxConsecutiveNonemptySamples':longest,'frames':rows};results.append(result)
   sheet=Image.new('RGB',(1280,360*math.ceil(len(tiles)/2)))
   for i,tile in enumerate(tiles):sheet.paste(tile,((i%2)*640,(i//2)*360))
   sheet.save(a.output/f'{name}-sheet.jpg')
 report={'sessionId':a.session.name,'modelSha256':hashlib.sha256(model.read_bytes()).hexdigest(),'threshold':.54,'nmsIoU':.5,'scope':'Development probes around known false positive/real construction contexts; nonempty frame counts do not measure track persistence, accuracy or clearance. No threshold tuning.','windows':results}
 (a.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps([{k:v for k,v in r.items() if k!='frames'} for r in results]),flush=True)
if __name__=='__main__':main()
