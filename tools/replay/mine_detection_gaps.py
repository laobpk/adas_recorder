"""ID-independent spatial detection-gap candidates, not ground-truth misses or risk estimates."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from evaluate_vehicles import box_valid
from refinement import iou


GROUPS={0:'person',1:'two_wheeler',3:'two_wheeler',2:'motor_vehicle',5:'motor_vehicle',7:'motor_vehicle'}


def mine(run,max_span=1.0,threshold=.3):
    if run.get('status')!='complete' or not run.get('frames'):
        raise ValueError('Completed nonempty run required')
    fps=run['params']['fps']
    if not math.isfinite(fps) or fps<=0 or not 0<threshold<=1 or not math.isfinite(max_span) or max_span<=0:
        raise ValueError('Invalid policy')
    frames=run['frames'];times=[f['time'] for f in frames]
    if any(not math.isfinite(t) for t in times) or any(b<=a for a,b in zip(times,times[1:])):
        raise ValueError('Invalid times')
    objects=[[(i,o) for i,o in enumerate(f['objects']) if o['classId'] in GROUPS] for f in frames]
    if any(not box_valid(o['box']) for row in objects for _,o in row):raise ValueError('Invalid box')
    events=[];unresolved=0
    for start,row in enumerate(objects[:-1]):
        for object_index,obj in row:
            missing=[];closed=False
            for end in range(start+1,len(frames)):
                if times[end]-times[end-1]>1.5/fps or times[end]-times[start]>max_span+1e-6:
                    break
                options=[(iou(obj['box'],other['box']),j,other) for j,other in objects[end]
                         if GROUPS[other['classId']]==GROUPS[obj['classId']]]
                best=max(options,key=lambda p:p[0],default=None)
                if best and best[0]>=threshold:
                    closed=True
                    if missing:
                        a,b,c,d=obj['box'];center=(a+c)/2
                        events.append({'startIndex':start,'endIndex':end,'beforeTime':times[start],
                            'afterTime':times[end],'beforeObjectIndex':object_index,'afterObjectIndex':best[1],
                            'group':GROUPS[obj['classId']],'missingSamples':len(missing),
                            'firstMissingTime':times[missing[0]],'lastMissingTime':times[missing[-1]],
                            'missingSampleSpanSeconds':times[missing[-1]]-times[missing[0]],
                            'bracketSpanSeconds':times[end]-times[start],
                            'beforeBox':obj['box'],'afterBox':best[2]['box'],
                            'centralImageCandidate':.25<=center<=.75 and .4<=d<=.95,
                            'groundTruth':False})
                    break
                missing.append(end)
            # Unclosed absence can be exiting/occlusion or end of interval, not a measured miss.
            if missing and not closed:unresolved+=1
    events.sort(key=lambda e:(not e['centralImageCandidate'],-e['bracketSpanSeconds'],e['beforeTime']))
    return {'runId':run['id'],'sessionId':run['sessionId'],'sourceSignature':run['sourceSignature'],
            'scope':'Spatial endpoint candidates only; no identity, true miss duration, ego lane, or collision risk',
            'policy':{'iou':threshold,'maxBracketSeconds':max_span,'maxSampleGapSeconds':1.5/fps,
                      'usesFutureFrames':True,'trackIdsUsed':False,'centralBand':'x center .25-.75, box bottom .4-.95; review priority only'},
            'summary':{'events':len(events),'centralImageCandidates':sum(e['centralImageCandidate'] for e in events),
                       'unclosedAbsenceStarts':unresolved},'events':events}


def main():
    import av
    from PIL import Image,ImageDraw
    from mine_perception_cases import extract
    from perception import signature,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('run',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--sheets',type=int,default=8)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    if args.sheets<0:raise ValueError('Negative sheet count')
    raw=args.run.read_bytes();run=json.loads(raw)
    folder=(args.root/run['sessionId']).resolve()
    if folder.parent!=args.root.resolve() or signature(folder)!=run['sourceSignature']:raise ValueError('Source changed')
    result=mine(run);result['inputSha256']=hashlib.sha256(raw).hexdigest()
    args.output.mkdir(parents=True)
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for number,event in enumerate(result['events'][:args.sheets],1):
            sheet=Image.new('RGB',(960,490),'#171717');draw=ImageDraw.Draw(sheet)
            draw.text((8,6),f'{number} {event["group"]} | {event["missingSamples"]} absent samples | UNVERIFIED',fill='white')
            indices=[event['startIndex'],(event['startIndex']+event['endIndex'])//2,event['endIndex']]
            for column,index in enumerate(indices):
                frame=run['frames'][index];image,actual=extract(container,stream,frame['time'])
                if abs(actual-frame['time'])>1e-5:raise ValueError('Wrong frame')
                w,h=image.size;a,b,c,d=event['beforeBox']
                marked=image.copy()
                ImageDraw.Draw(marked).rectangle((a*w,b*h,c*w,d*h),outline='#ffdd50',width=2)
                sheet.paste(marked.resize((320,180)),(column*320,40))
                patch=image.crop((max(0,int(a*w)-40),max(0,int(b*h)-40),min(w,int(c*w)+40),min(h,int(d*h)+40)))
                patch.thumbnail((310,230));sheet.paste(patch,(column*320+(320-patch.width)//2,235))
                draw.text((column*320+8,25),f'{actual:.3f}s',fill='white')
            draw.text((8,475),'Fixed reference region, NOT a predicted obstacle or tracked box.',fill='white')
            name=f'gap-{number:02d}.jpg';sheet.save(args.output/name,quality=94);event['sheet']=name
    write_json(args.output/'gaps.json',result)
    print(json.dumps(result['summary']))


if __name__=='__main__':main()
