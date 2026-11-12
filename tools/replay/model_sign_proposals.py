"""Export uncovered full-frame speed-type model proposals for separate verification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from refinement import iou


def uncovered(predictions, existing):
    added=[]
    for obj in sorted(predictions,key=lambda p:p['score'],reverse=True):
        if obj['modelClass']!='P-127' or obj['score']<.25:continue
        if any(iou(obj['box'],box)>=.3 for box in existing+[o['box'] for o in added]):continue
        added.append(obj)
    return added


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('candidates',type=Path);p.add_argument('model',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Output exists')
    raw=a.candidates.read_bytes();doc=json.loads(raw);modelraw=a.model.read_bytes();model=json.loads(modelraw)
    indices=[i for i,x in enumerate(model['inputs']) if x['sha256']==hashlib.sha256(raw).hexdigest()]
    if len(indices)!=1:raise ValueError('Model source mismatch')
    output=[];seen=set()
    for case in doc['cases']:
        frame=case['frame'];key=(case['sessionId'],case['time'],frame['imageSha256'])
        if key in seen:continue
        seen.add(key)
        branches=[r for r in model['rows'] if r['sourceIndex']==indices[0] and r['caseId']==case['id'] and r['mode']=='full']
        if len(branches)!=1:raise ValueError('Missing full result')
        row=branches[0]
        if (row['sessionId'],row['time'],row['imageSha256'])!=key:raise ValueError('Frame mismatch')
        existing=[c['box'] for c in doc['cases'] if (c['sessionId'],c['time'],c['frame']['imageSha256'])==key]
        for proposal in uncovered(row['predictions'],existing):
            source=dict(frame,image=os.path.relpath((a.candidates.parent/frame['image']).resolve(),a.output.parent.resolve()))
            output.append(dict(id=f'model-candidate-{len(output):02d}',sessionId=case['sessionId'],time=case['time'],
                frame=source,box=proposal['box'],proposalSource='full_model_not_red_mask',
                proposalModelScore=proposal['score'],signType='unknown',groundTruth=False))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(sourceSignature=doc['sourceSignature'],cases=output,
        parentCandidatesSha256=hashlib.sha256(raw).hexdigest(),modelEvidenceSha256=hashlib.sha256(modelraw).hexdigest(),
        scope='Additional proposals only, not confirmed signs; only frames represented by original candidates'),indent=2),encoding='utf-8')
    print(json.dumps({'added':len(output),'times':[c['time'] for c in output]}))


if __name__=='__main__':main()
