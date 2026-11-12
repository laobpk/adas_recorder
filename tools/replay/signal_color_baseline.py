"""Color evidence on candidate crops, NOT traffic-light type or permission to proceed."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from evaluate_vehicles import box_valid


def color_evidence(rgb):
    if rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8 or not rgb.size:
        raise ValueError('Nonempty uint8 RGB image required')
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    hue,saturation,value=cv2.split(hsv)
    bright=(saturation>=80)&(value>=180)
    masks={'red':((hue<=10)|(hue>=170))&bright,
           'yellow':(hue>=15)&(hue<=35)&bright,
           'green':(hue>=40)&(hue<=100)&bright}
    counts={k:int(v.sum()) for k,v in masks.items()}
    ranked=sorted(counts,key=counts.get,reverse=True)
    first,second=ranked[:2];minimum=max(6,math.ceil(rgb.shape[0]*rgb.shape[1]*.08))
    enough=counts[first]>=minimum
    ambiguous=counts[second]>=minimum and counts[second]>=counts[first]*.35
    cue=first if enough and not ambiguous else 'unknown'
    return {'colorCue':cue,'reason':'mixed_colors' if ambiguous else ('color_evidence' if enough else 'insufficient_color'),
            'pixelCounts':counts,'pixelFractions':{k:v/(rgb.shape[0]*rgb.shape[1]) for k,v in counts.items()},
            'minimumPixels':minimum,'trafficLightType':'unverified','signalState':'unknown',
            'direction':'unknown','applicability':'unknown','speedLimitKmh':None}


def main():
    from PIL import Image
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.cases.read_bytes();document=json.loads(raw);rows=[];crops=[]
    for case in document['cases']:
        if not box_valid(case['box']):raise ValueError('Invalid candidate box')
        # Evaluate the exact candidate frame only; adjacent crops are not tracked.
        source=case['context'][1]
        if abs(source['actualTime']-case['time'])>1e-5:raise ValueError('Candidate time mismatch')
        path=args.cases.parent/source['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=source['imageSha256']:raise ValueError('Image changed')
        image=Image.open(path).convert('RGB');w,h=image.size;a,b,c,d=case['box']
        bounds=(max(0,math.floor(a*w)),max(0,math.floor(b*h)),min(w,math.ceil(c*w)),min(h,math.ceil(d*h)))
        crop=image.crop(bounds);result=color_evidence(np.asarray(crop))
        rows.append(dict(result,caseId=case['id'],sessionId=case['sessionId'],time=source['actualTime'],
                         box=case['box'],cropPixels=list(bounds),imageSha256=source['imageSha256']))
        crops.append((case['id'],crop))
    args.output.mkdir(parents=True)
    for identifier,crop in crops:crop.save(args.output/(identifier+'.png'))
    result={'schemaVersion':1,'inputSha256':hashlib.sha256(raw).hexdigest(),
            'policy':'HSV heuristic, uncalibrated; no type classification, signal command, or limit OCR',
            'rows':rows}
    (args.output/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{'caseId':r['caseId'],'cue':r['colorCue'],'counts':r['pixelCounts']} for r in rows]))


if __name__=='__main__':main()
