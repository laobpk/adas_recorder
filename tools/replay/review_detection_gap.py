"""Record visibility feedback separately from automatic gap candidates and original annotations."""
import argparse
import hashlib
import json
from pathlib import Path


def context_predictions(objects, reference, bounds, group):
    from refinement import iou
    from mine_detection_gaps import GROUPS
    rows=[]
    for index,obj in enumerate(objects):
        if GROUPS.get(obj['classId']) != group or iou(bounds,obj['box'])<=0:
            continue
        rows.append({'objectIndex':index,'box':obj['box'],'score':obj['score'],
                     'referenceIou':iou(reference,obj['box'])})
    return rows


def review(document,event_index,status,note,author):
    if status not in ('occlusion_reported','visible_reported','uncertain'):
        raise ValueError('Unsupported visibility status')
    if not note.strip() or author not in ('user','assistant'):raise ValueError('Attribution required')
    if not 0<=event_index<len(document['events']):raise ValueError('Invalid event index')
    event=document['events'][event_index]
    return {'schemaVersion':1,'sessionId':document['sessionId'],'runId':document['runId'],
            'sourceSignature':document['sourceSignature'],'eventIndex':event_index,
            'beforeTime':event['beforeTime'],'afterTime':event['afterTime'],
            'beforeBox':event['beforeBox'],'afterBox':event['afterBox'],
            'visibilityStatus':status,'note':note,'author':author,
            'frameVisibilityLabels':[], 'eligibleForMissScoring':False,
            'decision':'Review per-frame visibility and detection geometry before judging a miss',
            'scope':'Interval feedback only; not per-frame visibility truth or detector accuracy'}


def main():
    import av
    from PIL import Image,ImageDraw
    from mine_perception_cases import extract
    from perception import signature,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('run',type=Path)
    parser.add_argument('gaps',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--event',type=int,default=0)
    parser.add_argument('--status',required=True);parser.add_argument('--note',required=True)
    parser.add_argument('--author',choices=['user','assistant'],required=True)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes();gapraw=args.gaps.read_bytes()
    run,gaps=json.loads(raw),json.loads(gapraw)
    if gaps['inputSha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Changed predictions')
    folder=(args.root/run['sessionId']).resolve()
    if folder.parent!=args.root.resolve() or signature(folder)!=run['sourceSignature']:raise ValueError('Changed video')
    result=review(gaps,args.event,args.status,args.note,args.author)
    result['candidateFileSha256']=hashlib.sha256(gapraw).hexdigest()
    event=gaps['events'][args.event];indices=list(range(event['startIndex'],event['endIndex']+1))
    args.output.mkdir(parents=True)
    sheet=Image.new('RGB',(960,280*((len(indices)+2)//3)),'#181818')
    records=[]
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for number,index in enumerate(indices):
            frame=run['frames'][index];image,actual=extract(container,stream,frame['time'])
            if abs(actual-frame['time'])>1e-5:raise ValueError('Frame mismatch')
            filename=f'frame-{index}.png';image.save(args.output/filename)
            w,h=image.size;a,b,c,d=event['beforeBox']
            marked=image.copy();draw=ImageDraw.Draw(marked)
            draw.rectangle((a*w,b*h,c*w,d*h),outline='#00c8ff',width=2)
            bounds=(max(0,int(a*w)-55),max(0,int(b*h)-45),min(w,int(c*w)+55),min(h,int(d*h)+45))
            normalized=[bounds[0]/w,bounds[1]/h,bounds[2]/w,bounds[3]/h]
            context=context_predictions(frame['objects'],event['beforeBox'],normalized,event['group'])
            rows=[row for row in context if row['referenceIou']>0]
            for row in context:
                x1,y1,x2,y2=row['box']
                draw.rectangle((x1*w,y1*h,x2*w,y2*h),outline='#ffdd50',width=1)
            patch=marked.crop(bounds);patch=patch.resize((patch.width*2,patch.height*2))
            patch.thumbnail((310,240))
            x,y=(number%3)*320,(number//3)*280
            sheet.paste(patch,(x+(320-patch.width)//2,y+30))
            ImageDraw.Draw(sheet).text((x+8,y+8),f'{actual:.3f}s | frame {index}',fill='white')
            records.append({'frameIndex':index,'time':actual,'image':filename,
                            'imageSha256':hashlib.sha256((args.output/filename).read_bytes()).hexdigest(),
                            'overlappingPredictions':rows,'contextPredictions':context,
                            'contextBounds':normalized,'visibility':'unreviewed'})
    sheet.save(args.output/'context.png')
    result['samples']=records
    result['legend']='Cyan fixed reference; yellow existing same-group detections intersecting crop; no new detections'
    write_json(args.output/'review.json',result)
    print(json.dumps({'samples':len(records),'status':result['visibilityStatus']}))


if __name__=='__main__':main()
