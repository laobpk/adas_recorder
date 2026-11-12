"""Motion evidence on confirmed development frames and unverified mined cases."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw

from lamp_motion import POLICY, motion
from mine_perception_cases import extract
from perception import signature, write_json


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    reports=args.root/'adas-recorder/reports'
    source=reports/'20261022_lamp_evidence_cases/report.json'
    manifest_path=reports/'20261021_perception_cases/cases.json'
    annotations=reports/'20261020_channel_order/annotation-snapshot.json'
    old=json.loads(source.read_text(encoding='utf-8'))
    cases=json.loads(manifest_path.read_text(encoding='utf-8'))
    dataset=json.loads(annotations.read_text(encoding='utf-8'))
    if hashlib.sha256(annotations.read_bytes()).hexdigest()!=old['annotationSha256'] or hashlib.sha256(manifest_path.read_bytes()).hexdigest()!=old['caseManifestSha256']:
        raise ValueError('Input manifest changed')
    contexts={};context_hashes={}
    for sample in dataset['samples']:
        if not sample['id'].startswith('night'):continue
        folder=(args.root/sample['sessionId']).resolve()
        if folder.parent!=args.root.resolve() or signature(folder)!=sample['sourceSignature']:raise ValueError('Video changed')
        current_path=reports/'20261018_vehicle_eval'/sample['image']
        if hashlib.sha256(current_path.read_bytes()).hexdigest()!=sample['imageSha256']:raise ValueError('Annotation image changed')
        with av.open(str(folder/'camera.mp4')) as container:
            stream=container.streams.video[0]
            previous,t0=extract(container,stream,sample['time']-.2)
            following,t2=extract(container,stream,sample['time']+.2)
        current=Image.open(current_path).convert('RGB')
        frames=[np.asarray(im) for im in (previous,current,following)]
        contexts[sample['id']]=(frames,[t0,sample['time'],t2])
        context_hashes[sample['id']]=[hashlib.sha256(a.tobytes()).hexdigest() for a in frames]
    for case in cases['cases']:
        frames=[];times=[]
        for ctx in case['context']:
            path=(manifest_path.parent/ctx['image']).resolve()
            if path.parent!=manifest_path.parent.resolve() or hashlib.sha256(path.read_bytes()).hexdigest()!=ctx['imageSha256']:raise ValueError('Case image changed')
            frames.append(np.asarray(Image.open(path).convert('RGB')));times.append(ctx['actualTime'])
        contexts[case['id']]=(frames,times)
        context_hashes[case['id']]=[hashlib.sha256(a.tobytes()).hexdigest() for a in frames]
    rows=[];summary=defaultdict(lambda:{'regions':0,'staticPair':0,'motionPair':0})
    for row in old['rows']:
        frames,times=contexts[row['sampleId']]
        result=motion(*frames,row['box'],times)
        output={k:v for k,v in row.items() if k!='evidence'}
        output.update(times=times,motion=result);rows.append(output)
        count=summary[row['group']+':'+row['category']];count['regions']+=1
        count['staticPair']+=int(result['staticPair']);count['motionPair']+=int(result['motionPair'])
        if row['sampleId'] in ('night-05','case-050'):
            image=Image.fromarray(frames[1]);draw=ImageDraw.Draw(image)
            for kind in ('red','white'):
                for track in result['kinds'][kind]['after']:
                    if track['valid']:
                        x,y=track['from'];u,v=track['to']
                        draw.ellipse((x-2,y-2,x+2,y+2),outline='#ffe04c')
                        draw.line((x,y,u,v),fill='#40d5ff',width=2)
            image.save(args.output/f'{row["sampleId"]}-{row["group"]}-{row.get("index",0)}.jpg',quality=93)
    write_json(args.output/'report.json',{'policy':POLICY,'scope':'Offline optical-flow diagnostic, not identity or ground truth',
        'sourceReportSha256':hashlib.sha256(source.read_bytes()).hexdigest(),'decodedContextSha256':context_hashes,
        'vehicleBaseline':old['vehicleBaseline'],'summary':dict(summary),'rows':rows})
    print(json.dumps(dict(summary),indent=2))


if __name__=='__main__':main()
