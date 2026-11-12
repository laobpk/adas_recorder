"""Classify YOLOP development errors without altering confirmed annotations."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw

from audit_fusion_errors import classify
from perception import write_json


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    reports=args.root/'adas-recorder/reports'
    source=reports/'20261022_yolop_objects_filtered'
    data=json.loads((source/'annotation-snapshot.json').read_text(encoding='utf-8'))
    runs={sid:json.loads((source/f'yolop_full-{sid}.json').read_text(encoding='utf-8')) for sid in ('20261016_073745','20261016_181748')}
    rows=[];counts={'day':Counter(),'night':Counter()}
    for sample in data['samples']:
        run=runs[sample['sessionId']]
        if run['sourceSignature']!=sample['sourceSignature']:raise ValueError('Source mismatch')
        frame=next(f for f in run['frames'] if abs(f['time']-sample['time'])<1e-6)
        classified=classify(sample['objects'],frame['objects'])
        group=sample['id'].split('-')[0];counts[group].update(o['category'] for o in classified)
        path=reports/'20261018_vehicle_eval'/sample['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sample['imageSha256']:raise ValueError('Image changed')
        image=Image.open(path).convert('RGB');draw=ImageDraw.Draw(image);w,h=image.size
        for obj in sample['objects']:draw.rectangle(tuple(v*(w if i%2==0 else h) for i,v in enumerate(obj['box'])),outline='#40e880',width=1)
        errors=[]
        for index,obj in enumerate(classified):
            if obj['category']=='matched':continue
            errors.append(dict(obj,index=index,widthPixels=(obj['box'][2]-obj['box'][0])*w))
            box=tuple(v*(w if i%2==0 else h) for i,v in enumerate(obj['box']))
            draw.rectangle(box,outline='#ff5050',width=2)
            draw.text((box[0],max(26,box[1]-12)),f'{index} {obj["score"]:.2f}',fill='yellow')
        draw.rectangle((0,0,w,24),fill='#151515');draw.text((8,6),f'{sample["id"]} | green: human | red: unmatched predictions',fill='white')
        image.save(args.output/f'{sample["id"]}.jpg',quality=94)
        rows.append({'sampleId':sample['id'],'time':sample['time'],'errors':errors})
    result={'scope':'Development matching diagnosis, not new ground truth','groups':{k:dict(v) for k,v in counts.items()},'rows':rows}
    write_json(args.output/'report.json',result);print(json.dumps(result['groups']))


if __name__=='__main__':main()
