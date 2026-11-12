"""Verify hybrid nonvehicle preservation, then probe reviewed images offline."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from combine_vehicle_detectors import REPLACED_CLASSES
from refinement import iou


def audit(general, hybrid):
    for key in ('sessionId','sourceSignature','imageSize','params'):
        if general[key]!=hybrid[key]:raise ValueError('Mismatched '+key)
    if general['status']!='complete' or hybrid['status']!='complete':raise ValueError('Incomplete run')
    if len(general['frames'])!=len(hybrid['frames']):raise ValueError('Frame count differs')
    counts=Counter();differences=[]
    for index,(g,h) in enumerate(zip(general['frames'],hybrid['frames'])):
        if abs(g['time']-h['time'])>1e-6:raise ValueError('Frame time differs')
        expected=[o for o in g['objects'] if o['classId'] not in REPLACED_CLASSES]
        actual=[{k:v for k,v in o.items() if k!='detectorSource'} for o in h['objects']
                if o.get('detectorSource')=='yolox_nonvehicle']
        unexpected=[o for o in h['objects'] if o['classId'] not in REPLACED_CLASSES
                    and o.get('detectorSource')!='yolox_nonvehicle']
        if actual!=expected or unexpected:differences.append(index)
        counts.update(o['classId'] for o in expected)
    return {'frames':len(general['frames']),'nonvehicleObservations':sum(counts.values()),
            'classCounts':dict(counts),'differentFrames':differences,'exactlyPreserved':not differences}


def main():
    import numpy as np
    from PIL import Image
    from perception import Engine,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('general',type=Path);parser.add_argument('hybrid',type=Path)
    parser.add_argument('review',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=[p.read_bytes() for p in (args.general,args.hybrid,args.review)]
    general,hybrid,review=map(json.loads,raw)
    preservation=audit(general,hybrid)
    if review['sourceSignature']!=general['sourceSignature'] or review['runId']!=hybrid['id']:
        raise ValueError('Review source mismatch')
    engine=Engine()
    if engine.model_info!=general['modelSha256']:raise ValueError('Models changed')
    context=[];probes=[]
    for sample in review['samples']:
        frame=general['frames'][sample['frameIndex']]
        if abs(frame['time']-sample['time'])>1e-6:raise ValueError('Review frame mismatch')
        region=sample['contextBounds']
        context.append({'frameIndex':sample['frameIndex'],'time':frame['time'],
            'nearbyGeneralObjects':[dict(o,objectIndex=i) for i,o in enumerate(frame['objects'])
                                    if iou(region,o['box'])>0]})
    for sample in (review['samples'][0],review['samples'][-1]):
        path=args.review.parent/sample['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sample['imageSha256']:raise ValueError('Image changed')
        rgb=np.asarray(Image.open(path).convert('RGB'))
        frame=general['frames'][sample['frameIndex']]
        baseline=engine.infer(rgb,general['params'])['objects']
        if baseline!=frame['objects']:raise ValueError('Baseline reproduction differs')
        low=engine.infer(rgb,dict(general['params'],threshold=.1))['objects']
        height,width=rgb.shape[:2];a,b,c,d=sample['contextBounds']
        x1,y1,x2,y2=round(a*width),round(b*height),round(c*width),round(d*height)
        cropped=engine.infer(rgb[y1:y2,x1:x2],dict(general['params'],threshold=.1))['objects']
        mapped=[]
        for obj in cropped:
            l,t,r,bottom=obj['box']
            mapped.append(dict(obj,box=[(x1+l*(x2-x1))/width,(y1+t*(y2-y1))/height,
                                       (x1+r*(x2-x1))/width,(y1+bottom*(y2-y1))/height]))
        probes.append({'frameIndex':sample['frameIndex'],'time':frame['time'],'imageSha256':sample['imageSha256'],
            'baselineExactlyReproduced':True,'probeScoreThreshold':.1,'allProbeObjects':low,
            'nearbyProbeObjects':[o for o in low if iou(sample['contextBounds'],o['box'])>0],
            'contextBounds':sample['contextBounds'],'cropPixels':[x1,y1,x2,y2],
            'cropProbeObjectsGlobal':mapped,'cropScope':'Diagnostic selected crop, not full-scene inference or confirmed labels'})
    result={'scope':'Preservation and diagnostic full-frame inference only; no person truth or default changes',
            'inputHashes':[hashlib.sha256(r).hexdigest() for r in raw],'modelHashes':engine.model_info,
            'preservation':preservation,'context':context,'probes':probes}
    write_json(args.output,result)
    print(json.dumps({'preservation':preservation,'probes':probes}))


if __name__=='__main__':main()
