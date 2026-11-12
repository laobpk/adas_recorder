"""Merge same-frame proposal evidence without selecting a favorable crop."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from PIL import Image
from evaluate_vehicles import box_valid
from group_sign_observations import reading
from refinement import iou


def merge(rows):
    frames=defaultdict(list)
    for row in rows:
        if not box_valid(row['box']):raise ValueError('Invalid box')
        frames[(row['sessionId'],row['time'])].append(row)
    output=[]
    for (session,t),items in sorted(frames.items()):
        if len({(r['rgbSha256'],tuple(r['imageSize'])) for r in items})!=1:
            raise ValueError('Different decoded images for same session/time')
        pending=set(range(len(items)))
        while pending:
            component={min(pending)};front=list(component)
            while front:
                n=front.pop()
                neighbors={j for j in pending-component if iou(items[n]['box'],items[j]['box'])>=.5}
                component.update(neighbors);front.extend(neighbors)
            pending-=component
            indices=sorted(component)
            members=[items[i] for i in indices]
            ambiguous=any(iou(items[i]['box'],items[j]['box'])<.5 for i in indices for j in indices)
            labels=sorted({label for r in members for label in r['modelLabels']})
            value,ocr_reason=reading([v for r in members for v in r['ocrEvidence']])
            if ambiguous:reason='ambiguous_overlap_chain'
            elif 'P-127' in labels and labels!=['P-127']:reason='type_conflict'
            elif ocr_reason=='conflict':reason='ocr_conflict'
            elif not any(r['reason']=='joint_candidate' for r in members):reason='no_joint_support'
            elif value is None:reason='ocr_insufficient'
            else:reason='joint_candidate'
            output.append(dict(sessionId=session,time=t,rgbSha256=members[0]['rgbSha256'],
                observedFrames=1,sourceCount=len(members),boxes=[r['box'] for r in members],
                reason=reason,value=value if reason=='joint_candidate' else None,
                rawIntegerReading=value,modelLabels=labels,members=members,
                objectType='unknown',applicability='unknown',effectiveSpeedLimitKmh=None))
    return output


def load(joint_path,model_path):
    raw=joint_path.read_bytes();joint=json.loads(raw);model_raw=model_path.read_bytes();model=json.loads(model_raw)
    if hashlib.sha256(model_raw).hexdigest()!=joint['modelEvidenceSha256']:raise ValueError('Model evidence changed')
    rows=[]
    for dataset in joint['datasets']:
        source=model['inputs'][dataset['sourceIndex']];path=Path(source['path']);case_raw=path.read_bytes()
        if hashlib.sha256(case_raw).hexdigest()!=source['sha256']:raise ValueError('Cases changed')
        cases={c['id']:c for c in json.loads(case_raw)['cases']}
        for row in dataset['rows']:
            case=cases[row['caseId']];frame=case.get('frame') or case['context'][1]
            if row['sessionId']!=case['sessionId'] or row['time']!=case['time'] or row['box']!=case['box'] or row['imageSha256']!=frame['imageSha256']:
                raise ValueError('Joint source mismatch')
            image_path=path.parent/frame['image']
            if hashlib.sha256(image_path.read_bytes()).hexdigest()!=frame['imageSha256']:raise ValueError('Image changed')
            with Image.open(image_path) as original:
                image=original.convert('RGB');size=list(image.size)
                pixel_hash=hashlib.sha256(image.tobytes()).hexdigest()
            rows.append(dict(row,rgbSha256=pixel_hash,imageSize=size,
                sourceJointSha256=hashlib.sha256(raw).hexdigest(),sourceJoint=str(joint_path.resolve())))
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--input',action='append',nargs=2,type=Path,required=True,metavar=('JOINT','MODEL'))
    args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    if len({str(pair[0].resolve()) for pair in args.input})!=len(args.input):raise ValueError('Duplicate joint input')
    rows=[r for joint,model in args.input for r in load(joint,model)]
    result=merge(rows)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(dict(inputRows=len(rows),iouThreshold=.5,
        scope='Same-frame geometric evidence reconciliation only; no guaranteed sign identity',rows=result),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(inputRows=len(rows),mergedRows=len(result),multiSource=[
        {'time':r['time'],'sources':r['sourceCount'],'reason':r['reason'],'value':r['value']} for r in result if r['sourceCount']>1],
        accepted=[{'time':r['time'],'value':r['value']} for r in result if r['value'] is not None])))


if __name__=='__main__':main()
