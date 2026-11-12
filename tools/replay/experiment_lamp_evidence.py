"""Evaluate lamp evidence coverage without modifying detections or human labels."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from audit_fusion_errors import classify
from evaluate_vehicles import evaluate
from lamp_evidence import POLICY, evidence
from perception import write_json
from refinement import VEHICLES


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--cases',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    reports=args.root/'adas-recorder/reports'
    annotation=reports/'20261020_channel_order/annotation-snapshot.json'
    dataset=json.loads(annotation.read_text(encoding='utf-8'))
    subset=dict(dataset,samples=[s for s in dataset['samples'] if s['id'].startswith('night')])
    run_path=reports/'20261020_bgr_night_sequence/fusion.json'
    run=json.loads(run_path.read_text(encoding='utf-8'))
    baseline=evaluate(subset,{run['sessionId']:run})
    rows=[]
    for sample in subset['samples']:
        path=reports/'20261018_vehicle_eval'/sample['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sample['imageSha256']:
            raise ValueError('Image changed')
        image=Image.open(path).convert('RGB');rgb=np.asarray(image)
        if list(image.size)!=sample['imageSize']:raise ValueError('Image size differs')
        frame=next(f for f in run['frames'] if abs(f['time']-sample['time'])<1e-6)
        predictions=classify(sample['objects'],[o for o in frame['objects'] if o['classId'] in VEHICLES])
        groups={'human_vehicle': sample['objects'], 'prediction':predictions}
        for group,objects in groups.items():
            for index,obj in enumerate(objects):
                result=evidence(rgb,obj['box'])
                rows.append({'sampleId':sample['id'],'time':sample['time'],'group':group,
                             'category':obj.get('category','human_vehicle'),'index':index,'box':obj['box'],'evidence':result})
        panel=image.copy();draw=ImageDraw.Draw(panel)
        for obj in sample['objects']:
            result=evidence(rgb,obj['box'])
            draw.rectangle(result['regionPixels'],outline='#40e88a',width=2)
            for kind,color in [('red','#ff5050'),('white','#50d5ff')]:
                for component in result['components'][kind]:draw.rectangle(component['boxPixels'],outline=color,width=1)
        draw.rectangle((0,0,image.width,24),fill='#151515')
        draw.text((8,6),f'{sample["id"]} | green: human vehicle | red/cyan: unverified bright components',fill='white')
        panel.save(args.output/f'{sample["id"]}.jpg',quality=94)
    case_hash=None
    if args.cases:
        case_hash=hashlib.sha256(args.cases.read_bytes()).hexdigest()
        cases=json.loads(args.cases.read_text(encoding='utf-8'))
        for case in cases['cases']:
            center=case['context'][1]
            path=(args.cases.parent/center['image']).resolve()
            if path.parent != args.cases.parent.resolve() or hashlib.sha256(path.read_bytes()).hexdigest()!=center['imageSha256']:
                raise ValueError('Case image changed or path invalid')
            image=Image.open(path).convert('RGB')
            rows.append({'sampleId':case['id'],'time':center['actualTime'],'group':'unverified_case',
                         'category':case['kind'],'box':case['box'],'evidence':evidence(np.asarray(image),case['box'])})
    summary=defaultdict(lambda:{'regions':0,'redPair':0,'whitePair':0,'eitherPair':0,'neitherPair':0})
    for row in rows:
        group=row['group']+':'+row['category'];s=summary[group];r=row['evidence']
        s['regions']+=1;s['redPair']+=int(r['hasRedPair']);s['whitePair']+=int(r['hasWhitePair'])
        s['eitherPair']+=int(r['hasRedPair'] or r['hasWhitePair']);s['neitherPair']+=int(not(r['hasRedPair'] or r['hasWhitePair']))
    write_json(args.output/'report.json',{'policy':POLICY,'scope':'Development coverage only, no lamp ground truth; predictions unchanged',
        'annotationSha256':hashlib.sha256(annotation.read_bytes()).hexdigest(),
        'predictionSha256':hashlib.sha256(run_path.read_bytes()).hexdigest(),
        'caseManifestSha256':case_hash,
        'vehicleBaseline':baseline,'summary':dict(summary),'rows':rows})
    print(json.dumps(dict(summary),indent=2))


if __name__=='__main__':main()
