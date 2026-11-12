"""Export original frames around a sign encounter; preview region is not a tracked box."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def sample_times(start, seconds, fps):
    if not all(math.isfinite(v) for v in (start,seconds,fps)) or start<0 or not 0<seconds<=10 or not 1<=fps<=15:
        raise ValueError('Invalid bounded window')
    return [start+i/fps for i in range(math.floor(seconds*fps)+1)]


def main():
    import av
    from PIL import Image,ImageDraw
    from mine_perception_cases import extract
    from perception import signature,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('run',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--start',type=float,required=True);parser.add_argument('--seconds',type=float,default=2)
    parser.add_argument('--fps',type=float,default=4)
    parser.add_argument('--session-id')
    args=parser.parse_args();times=sample_times(args.start,args.seconds,args.fps)
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes();run=json.loads(raw)
    session_id=run.get('sessionId',args.session_id)
    if not session_id:raise ValueError('Session ID required')
    folder=(args.root/session_id).resolve()
    if folder.parent!=args.root.resolve() or signature(folder)!=run['sourceSignature']:raise ValueError('Changed source')
    args.output.mkdir(parents=True);rows=[]
    sheet=Image.new('RGB',(1200,250*math.ceil(len(times)/3)),'#181818')
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for index,t in enumerate(times):
            image,actual=extract(container,stream,t);name=f'frame-{index:02d}.png';image.save(args.output/name)
            rows.append({'index':index,'requestedTime':t,'actualTime':actual,'image':name,
                         'imageSha256':hashlib.sha256((args.output/name).read_bytes()).hexdigest()})
            w,h=image.size;crop=image.crop((int(w*.6),int(h*.25),w,int(h*.65)))
            crop.thumbnail((395,220));x,y=(index%3)*400,(index//3)*250
            sheet.paste(crop,(x,y+25));ImageDraw.Draw(sheet).text((x+5,y+5),f'{index}: {actual:.6f}s',fill='white')
    sheet.save(args.output/'contact.png')
    write_json(args.output/'frames.json',{'sessionId':session_id,'sourceSignature':run['sourceSignature'],
        'inputSha256':hashlib.sha256(raw).hexdigest(),'frames':rows,
        'scope':'Original frames; fixed right-side overview only, not tracking or automatic sign detection'})
    print(json.dumps({'frames':len(rows)}))


if __name__=='__main__':main()
