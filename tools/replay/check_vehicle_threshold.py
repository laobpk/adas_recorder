"""Offline score filtering against selected positives and reviewed class errors only."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

from evaluate_selected_vehicles import evaluate
from refinement import VEHICLES


def sweep(cases, negatives, thresholds):
    rows=[]
    for threshold in thresholds:
        if not math.isfinite(threshold) or not 0<=threshold<=1:
            raise ValueError('Invalid score threshold')
        groups=[]
        for name,dataset,original in cases:
            if threshold<original['params']['threshold']:
                raise ValueError('Cannot recover discarded low-score predictions')
            run=copy.deepcopy(original)
            for frame in run['frames']:
                frame['objects']=[o for o in frame['objects']
                                  if o['classId'] not in VEHICLES or o['score']>=threshold]
            result=evaluate(dataset,run)
            groups.append({'name':name,'matched':result['matched'],'selectedTargets':result['selectedTargets']})
        if any(n['label']!='not_motor_vehicle' or not 0<=n['score']<=1 for n in negatives):
            raise ValueError('Reviewed class errors required')
        rows.append({'scoreThreshold':threshold,'positiveGroups':groups,
                     'reviewedClassErrorsRetained':sum(n['score']>=threshold for n in negatives),
                     'reviewedClassErrorsTotal':len(negatives)})
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    base=args.manifest.parent
    manifest=json.loads(args.manifest.read_text(encoding='utf-8'))
    hashes={}
    def read(relative):
        path=(base/relative).resolve();raw=path.read_bytes()
        hashes[str(path)]=hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    cases=[(c['name'],read(c['dataset']),read(c['run'])) for c in manifest['cases']]
    run=read(manifest['reviewedRun']);review=read(manifest['review'])
    if (run['sourceSignature']!=review['sourceSignature'] or run['id']!=review['runId']):
        raise ValueError('Review source mismatch')
    negatives=[];seen=set()
    for label in manifest['labels']:
        key=(label['frameIndex'],label['objectIndex'])
        if any(type(i) is not int or i<0 for i in key):raise ValueError('Invalid observation index')
        if key in seen:raise ValueError('Duplicate label')
        seen.add(key)
        if not label.get('reviewer') or not label.get('note'):raise ValueError('Review attribution required')
        frame=run['frames'][key[0]];obj=frame['objects'][key[1]]
        source=next(s for s in review['samples'] if s['frameIndex']==key[0])
        image=(base/manifest['review']).parent/source['image']
        if hashlib.sha256(image.read_bytes()).hexdigest()!=source['imageSha256']:
            raise ValueError('Changed reviewed image')
        if abs(frame['time']-source['time'])>1e-6 or obj['classId'] not in VEHICLES:
            raise ValueError('Wrong observation')
        evidence=[p for p in source['contextPredictions'] if p['objectIndex']==key[1]]
        if len(evidence)!=1 or evidence[0]['box']!=obj['box'] or evidence[0]['score']!=obj['score']:
            raise ValueError('Changed reviewed prediction')
        negatives.append(dict(label,score=obj['score'],box=obj['box'],time=frame['time']))
    result={'scope':'Selected development targets and reviewed class errors; not precision or safety validation',
            'labels':negatives,'inputHashes':hashes,
            'rows':sweep(cases,negatives,manifest['thresholds'])}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result['rows']))


if __name__=='__main__':main()
