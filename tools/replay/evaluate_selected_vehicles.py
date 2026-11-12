"""Recall checks for selected visible targets; never score unannotated predictions as FP."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from evaluate_vehicles import box_valid, score_frame
from refinement import VEHICLES, iou


def evaluate(dataset, run, threshold=.5):
    if not math.isfinite(threshold) or not 0<threshold<=1:
        raise ValueError('Invalid IoU threshold')
    if dataset.get('scope') != 'selected_visible_motor_vehicles':
        raise ValueError('Selected-target scope required')
    if run.get('status') != 'complete':
        raise ValueError('Complete predictions required')
    rows=[]; seen=set()
    for sample in dataset['samples']:
        if sample['time'] in seen or not math.isfinite(sample['time']):
            raise ValueError('Duplicate or invalid time')
        seen.add(sample['time'])
        if not sample.get('reviewer') or sample.get('visibility') != 'visible':
            raise ValueError('Visible target review required')
        for key in ('sessionId','sourceSignature','imageSize'):
            if sample[key] != run[key]:
                raise ValueError('Source mismatch: '+key)
        truth=sample['objects']
        if not truth or any(o.get('classId') not in VEHICLES or not box_valid(o.get('box')) for o in truth):
            raise ValueError('Invalid selected targets')
        frames=[f for f in run['frames'] if abs(f['time']-sample['time'])<1e-6]
        if len(frames)!=1:
            raise ValueError('Exact prediction frame required')
        predicted=[o for o in frames[0]['objects'] if o['classId'] in VEHICLES]
        if any(not box_valid(o.get('box')) or not math.isfinite(o['score']) for o in predicted):
            raise ValueError('Invalid prediction')
        scores=score_frame(truth,predicted,threshold)
        rows.append({'time':sample['time'],'selectedTargets':len(truth),
                     'matched':scores['tp'],'unmatched':scores['fn'],
                     'bestIouPerTarget':[max((iou(t['box'],p['box']) for p in predicted),default=0)
                                         for t in truth]})
    matched=sum(r['matched'] for r in rows)
    total=sum(r['selectedTargets'] for r in rows)
    return {'runId':run['id'],'scope':dataset['scope'],'iouThreshold':threshold,
            'selectedTargets':total,'matched':matched,'unmatched':total-matched,
            'selectedTargetMatchRate':matched/total if total else None,
            'precision':None,'falsePositives':None,
            'limitation':'Selected development samples only; not full-scene recall, miss duration or safety accuracy',
            'rows':rows}


def main():
    from PIL import Image, ImageDraw
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('annotations',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('runs',type=Path,nargs='+')
    parser.add_argument('--iou-thresholds',type=float,nargs='+',default=[.5])
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    spec=json.loads(args.annotations.read_text(encoding='utf-8'))
    review_path=(args.annotations.parent/spec['review']).resolve()
    review=json.loads(review_path.read_text(encoding='utf-8'))
    dataset={'scope':'selected_visible_motor_vehicles','samples':[],
             'selection':'Assistant-drawn on raw images; previously inspected model outputs; development only'}
    previews=[]
    for entry in spec['samples']:
        sources=review.get('samples',review.get('selected',[]))
        matches=[s for s in sources if s['frameIndex']==entry['frameIndex']]
        if len(matches)!=1:raise ValueError('Missing or duplicate source frame')
        source=matches[0];path=review_path.parent/source['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=source['imageSha256']:
            raise ValueError('Image changed')
        image=Image.open(path).convert('RGB');w,h=image.size
        objects=[]
        for box in entry['pixelBoxes']:
            normalized=[box[0]/w,box[1]/h,box[2]/w,box[3]/h]
            if not box_valid(normalized):raise ValueError('Invalid manual box')
            objects.append({'classId':2,'box':normalized})
            ImageDraw.Draw(image).rectangle(box,outline='#00ff80',width=2)
        dataset['samples'].append({'sessionId':review['sessionId'],'sourceSignature':review['sourceSignature'],
            'time':source['time'],'imageSize':[w,h],'imageSha256':source['imageSha256'],
            'reviewer':spec['reviewer'],'visibility':entry['visibility'],'objects':objects})
        previews.append((entry['frameIndex'],image))
    results=[]
    for path in args.runs:
        raw=path.read_bytes();run=json.loads(raw)
        for threshold in args.iou_thresholds:
            result=evaluate(dataset,run,threshold)
            result['inputSha256']=hashlib.sha256(raw).hexdigest();results.append(result)
    args.output.mkdir(parents=True)
    for index,image in previews:image.save(args.output/f'manual-{index}.png')
    for name,data in (('dataset.json',dataset),('results.json',results)):
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))


if __name__=='__main__':main()
