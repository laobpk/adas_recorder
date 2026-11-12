"""Produce source-time overlays from recorded phone boxes; no model rerun or accuracy claim."""
import argparse, bisect, csv, json
from pathlib import Path
import av
from PIL import Image, ImageDraw

def run(folder, output):
    output.mkdir(parents=True, exist_ok=True)
    rows=[json.loads(x) for x in (folder/'perception.jsonl').read_text(encoding='utf-8').splitlines()]
    rows=[r for r in rows if 'vehicleBoxes' in r]
    callbacks=list(csv.DictReader((folder/'camera_timestamps.csv').open(encoding='utf-8')))
    origin=int(callbacks[0]['sensor_timestamp_ns'])
    stamps={int(x['sensor_timestamp_ns']) for x in callbacks}
    nonempty=[i for i,r in enumerate(rows) if r['vehicleBoxes']]
    isolated=[i for i in range(1,len(rows)-1) if not rows[i]['vehicleBoxes'] and rows[i-1]['vehicleBoxes'] and rows[i+1]['vehicleBoxes']]
    selected=sorted(set(nonempty[round(k*(len(nonempty)-1)/11)] for k in range(12))) if nonempty else []
    # Select up to four earliest isolated empty observations; temporal candidates, not proven misses.
    for i in isolated[:4]: selected.extend([i-1,i,i+1])
    selected=sorted(set(selected))
    c=av.open(str(folder/'camera.mp4'));s=c.streams.video[0]
    evidence=[];tiles=[]
    for i in selected:
        r=rows[i];target=(r['sensorTimestampNs']-origin)/1e9
        c.seek(max(0,int((target-.15)/float(s.time_base))),stream=s,backward=True)
        best=None;delta=float('inf')
        for frame in c.decode(s):
            t=float(frame.pts*s.time_base)
            if abs(t-target)<delta: best=frame;delta=abs(t-target)
            if t>target+.1: break
        if best is None: continue
        im=best.to_image().resize((640,360));draw=ImageDraw.Draw(im)
        for x1,y1,x2,y2,score in r['vehicleBoxes']:
            box=(x1*640/r['imageWidth'],y1*360/r['imageHeight'],x2*640/r['imageWidth'],y2*360/r['imageHeight'])
            draw.rectangle(box,outline='lime',width=2)
            draw.text((box[0],min(345,box[3]+2)),f'vehicle {score:.2f}',fill='yellow',stroke_width=1,stroke_fill='black')
        draw.rectangle((0,0,640,20),fill='black')
        draw.text((4,3),f'row {i} | {target:.3f}s | boxes {len(r["vehicleBoxes"])} | PTS error {delta*1000:.1f}ms',fill='white')
        im.save(output/f'frame-{i:04d}.jpg');tiles.append(im)
        evidence.append(dict(row=i,sourceSeconds=target,decodedPtsSeconds=float(best.pts*s.time_base),matchErrorMs=delta*1000,boxCount=len(r['vehicleBoxes'])))
    for start in range(0,len(tiles),12):
        group=tiles[start:start+12];sheet=Image.new('RGB',(1280,380*((len(group)+1)//2)), '#222222')
        for j,im in enumerate(group):sheet.paste(im,((j%2)*640,(j//2)*380))
        sheet.save(output/f'sheet-{start//12+1}.jpg')
    result=dict(observations=len(rows),nonempty=len(nonempty),sensorTimestampExactCallbackMatches=sum(r['sensorTimestampNs'] in stamps for r in rows),isolatedEmptyCandidates=len(isolated),sampled=evidence,method='Nearest decoded MP4 PTS to sensor timestamp minus first callback timestamp; source-frame audit, not completion-time display. No model rerun.',limitations='Count changes do not prove missed cars; candidates need visual review. Not full accuracy evaluation.')
    (output/'alignment.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='sampled'}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('session',type=Path);a.add_argument('--output',type=Path,required=True);args=a.parse_args();run(args.session,args.output)
