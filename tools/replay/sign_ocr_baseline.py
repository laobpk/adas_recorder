"""Local OCR evidence on selected sign candidates; digits are not effective speed limits."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import re
import time
from pathlib import Path


def text_evidence(text, score):
    if not isinstance(text,str) or not math.isfinite(score) or not 0<=score<=1:
        raise ValueError('Invalid OCR result')
    stripped=text.strip()
    return {'text':text,'score':score,
            'integerReading':int(stripped) if re.fullmatch(r'[0-9]{1,3}',stripped) else None,
            'signType':'unknown','speedLimitKmh':None,'applicability':'unknown'}


def inset_bounds(bounds, fraction):
    if not math.isfinite(fraction) or not 0<=fraction<=.3:
        raise ValueError('Inset must be between 0 and .3')
    x1,y1,x2,y2=bounds
    dx,dy=round((x2-x1)*fraction),round((y2-y1)*fraction)
    result=(x1+dx,y1+dy,x2-dx,y2-dy)
    if result[2]-result[0]<2 or result[3]-result[1]<2:raise ValueError('Inset too small')
    return result


def extend_bottom(bounds, fraction, height):
    if not math.isfinite(fraction) or not 0<=fraction<=2:raise ValueError('Invalid bottom extension')
    x1,y1,x2,y2=bounds
    return (x1,y1,x2,min(height,y2+round((y2-y1)*fraction)))


def main():
    import cv2
    import rapidocr
    from rapidocr import RapidOCR
    from PIL import Image
    import numpy as np
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases',type=Path);parser.add_argument('output',type=Path)
    selection=parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--case',action='append')
    selection.add_argument('--all-cases',action='store_true')
    parser.add_argument('--recognition-only',action='store_true')
    parser.add_argument('--inset',type=float,default=0)
    parser.add_argument('--bottom-extension',type=float,default=0)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.cases.read_bytes();document=json.loads(raw)
    selected=[c for c in document['cases'] if args.all_cases or c['id'] in args.case]
    if not args.all_cases and {c['id'] for c in selected}!=set(args.case):raise ValueError('Unknown case')
    engine=RapidOCR();rows=[]
    args.output.mkdir(parents=True)
    for case in selected:
        source=case['frame'] if 'frame' in case else case['context'][1]
        path=args.cases.parent/source['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=source['imageSha256']:raise ValueError('Image changed')
        if abs(source['actualTime']-case['time'])>1e-5:raise ValueError('Frame mismatch')
        image=Image.open(path).convert('RGB');w,h=image.size;a,b,c,d=case['box']
        if not 0<=a<c<=1 or not 0<=b<d<=1:raise ValueError('Invalid crop')
        bounds=(math.floor(a*w),math.floor(b*h),math.ceil(c*w),math.ceil(d*h))
        original_bounds=bounds
        bounds=inset_bounds(bounds,args.inset)
        bounds=extend_bottom(bounds,args.bottom_extension,h)
        crop=image.crop(bounds);crop.save(args.output/(case['id']+'.png'))
        bgr=cv2.cvtColor(np.asarray(crop),cv2.COLOR_RGB2BGR)
        variants=[]
        for scale in (1,4):
            enlarged=cv2.resize(bgr,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC) if scale!=1 else bgr
            start=time.perf_counter()
            result=engine(enlarged,use_det=not args.recognition_only,use_cls=not args.recognition_only)
            elapsed=time.perf_counter()-start
            readings=[text_evidence(t,float(s)) for t,s in zip(result.txts or (),result.scores or ())]
            boxes=getattr(result,'boxes',None)
            variants.append({'scale':scale,'recognitionOnly':args.recognition_only,'elapsedSeconds':elapsed,'readings':readings,
                             'textBoxesCropPixels':None if boxes is None else (boxes/scale).tolist()})
        rows.append({'caseId':case['id'],'sessionId':case['sessionId'],'time':source['actualTime'],
            'imageSha256':source['imageSha256'],'candidatePixels':original_bounds,
            'insetFraction':args.inset,'cropPixels':bounds,'variants':variants,
            'bottomExtension':args.bottom_extension,
            'speedLimitKmh':None,'signType':'unknown'})
    models=Path(rapidocr.__file__).parent/'models'
    output={'inputSha256':hashlib.sha256(raw).hexdigest(),'scope':'OCR only; no sign semantics or effective speed limit',
            'versions':{p:importlib.metadata.version(p) for p in ('rapidocr','onnxruntime','numpy','opencv-python-headless')},
            'modelHashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in models.glob('*.onnx')},'rows':rows}
    (args.output/'results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rows,ensure_ascii=True))


if __name__=='__main__':main()
