"""Export every removed observation and a time-balanced visual sample, never truth."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from evaluate_vehicles import box_valid
from refinement import VEHICLES


def candidates(run, low=.35, high=.4):
    if run.get('status')!='complete' or not 0<=low<high<=1:
        raise ValueError('Complete run and valid score band required')
    if low<run['params']['threshold']:raise ValueError('Unavailable lower scores')
    rows=[]
    for index,frame in enumerate(run['frames']):
        for object_index,obj in enumerate(frame['objects']):
            if obj['classId'] not in VEHICLES:continue
            if not box_valid(obj['box']) or not math.isfinite(obj['score']):raise ValueError('Invalid prediction')
            if low<=obj['score']<high:
                rows.append({'frameIndex':index,'objectIndex':object_index,'time':frame['time'],
                             'box':obj['box'],'score':obj['score'],'status':'unreviewed'})
    return rows


def sample(rows, limit=9):
    if limit<1:raise ValueError('Positive limit required')
    if len(rows)<=limit:return list(rows)
    # Spread through observation order; multiple observations are not distinct vehicles.
    return [rows[round(i*(len(rows)-1)/(limit-1))] for i in range(limit)] if limit>1 else [rows[0]]


def main():
    import av
    from PIL import Image,ImageDraw
    from mine_perception_cases import extract
    from perception import signature,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('run',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes();run=json.loads(raw)
    folder=(args.root/run['sessionId']).resolve()
    if folder.parent!=args.root.resolve() or signature(folder)!=run['sourceSignature']:raise ValueError('Source mismatch')
    rows=candidates(run);selected=sample(rows)
    args.output.mkdir(parents=True)
    sheet=Image.new('RGB',(1200,300*max(1,math.ceil(len(selected)/3))),'#171717')
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for number,row in enumerate(selected):
            image,actual=extract(container,stream,row['time'])
            if abs(actual-row['time'])>1e-5:raise ValueError('Wrong frame')
            filename=f'sample-{number+1:02d}.png';image.save(args.output/filename)
            row['image']=filename;row['imageSha256']=hashlib.sha256((args.output/filename).read_bytes()).hexdigest()
            w,h=image.size;a,b,c,d=row['box'];marked=image.copy()
            ImageDraw.Draw(marked).rectangle((a*w,b*h,c*w,d*h),outline='#ffdd50',width=1)
            patch=marked.crop((max(0,int(a*w)-60),max(0,int(b*h)-45),min(w,int(c*w)+60),min(h,int(d*h)+45)))
            patch=patch.resize((patch.width*2,patch.height*2));patch.thumbnail((390,260))
            x,y=(number%3)*400,(number//3)*300
            sheet.paste(patch,(x+(400-patch.width)//2,y+35))
            ImageDraw.Draw(sheet).text((x+8,y+8),f'{number+1} | {actual:.3f}s | score {row["score"]:.4f}',fill='white')
    sheet.save(args.output/'contact.png')
    write_json(args.output/'audit.json',{'runId':run['id'],'sessionId':run['sessionId'],
        'sourceSignature':run['sourceSignature'],'inputSha256':hashlib.sha256(raw).hexdigest(),
        'scoreBand':[.35,.4],'removedObservations':len(rows),'selected':selected,'allCandidates':rows,
        'scope':'Observation counts, not distinct vehicles or confirmed false positives'})
    print(json.dumps({'observations':len(rows),'visualSamples':len(selected)}))


if __name__=='__main__':main()
