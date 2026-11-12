"""Render original boxes with experimental sidecar IDs; no interpolation."""
import argparse
import hashlib
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw
from mine_perception_cases import extract
from perception import signature


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('run',type=Path)
    parser.add_argument('sidecar',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--indices',type=int,nargs='+',required=True)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes()
    run=json.loads(raw)
    sidecar=json.loads(args.sidecar.read_text(encoding='utf-8'))
    folder=(args.root/run['sessionId']).resolve()
    if (folder.parent!=args.root.resolve() or signature(folder)!=run['sourceSignature'] or
            sidecar['inputJsonSha256']!=hashlib.sha256(raw).hexdigest()):
        raise ValueError('Source mismatch')
    if len(run['frames'])!=len(sidecar['frames']):raise ValueError('Frame mismatch')
    sheet=Image.new('RGB',(1280,400*((len(args.indices)+1)//2)), '#161616')
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for tile,index in enumerate(args.indices):
            frame=run['frames'][index]
            row=sidecar['frames'][index]
            if frame['time']!=row['time']:raise ValueError('Time mismatch')
            image,actual=extract(container,stream,frame['time'])
            if list(image.size)!=run['imageSize']:raise ValueError('Size mismatch')
            image=image.resize((640,360))
            draw=ImageDraw.Draw(image)
            for entry in row['vehicles']:
                obj=frame['objects'][entry['objectIndex']]
                a,b,c,d=obj['box']
                color='#ffdd50' if entry['trackId'] else '#aaaaaa'
                draw.rectangle((a*640,b*360,c*640,d*360),outline=color,width=2)
                draw.text((a*640,max(0,b*360-12)),entry['trackId'] or '?',fill=color)
            x,y=(tile%2)*640,(tile//2)*400
            sheet.paste(image,(x,y+35))
            ImageDraw.Draw(sheet).text((x+8,y+8),f'{actual:.3f}s | ID experimental; ? unassigned',fill='white')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    sheet.save(args.output)
    print(str(args.output))


if __name__=='__main__':main()
