"""Three-frame geometric evidence for isolated boxes; never tracking or filtering."""
import argparse
import json
import math
from pathlib import Path

from audit_detection_stability import audit
from refinement import VEHICLES
from perception import write_json


def geometry(box):
    a,b,c,d = box
    return ((a+c)/2, (b+d)/2, c-a, d-b)


def candidates(previous, current, following, fraction):
    """Interpolate existing endpoints, without creating a detection."""
    cx,cy,cw,ch = geometry(current)
    result = []
    for left in previous:
        lx,ly,lw,lh = geometry(left['box'])
        for right in following:
            rx,ry,rw,rh = geometry(right['box'])
            if max(lw,cw,rw)/min(lw,cw,rw)>2 or max(lh,ch,rh)/min(lh,ch,rh)>2:
                continue
            if max(abs(cx-lx)/cw, abs(rx-cx)/cw, abs(cy-ly)/ch, abs(ry-cy)/ch)>3:
                continue
            error = math.hypot((cx-(lx+(rx-lx)*fraction))/cw,
                               (cy-(ly+(ry-ly)*fraction))/ch)
            if error <= .5:
                result.append({'beforeBox':left['box'], 'afterBox':right['box'],
                               'normalizedCenterError':error})
    return sorted(result, key=lambda x:x['normalizedCenterError'])


def diagnose(run):
    base = audit(run)
    frames = run['frames']
    indices = {f['time']:i for i,f in enumerate(frames)}
    records = []
    for event in base['events']:
        if event['kind'] != 'isolated_box':
            continue
        index = indices[event['time']]
        before, center, after = frames[index-1:index+2]
        fraction = (center['time']-before['time'])/(after['time']-before['time'])
        options = candidates([o for o in before['objects'] if o['classId'] in VEHICLES],
                             event['box'],
                             [o for o in after['objects'] if o['classId'] in VEHICLES], fraction)
        category = 'no_geometric_support' if not options else (
            'single_geometric_candidate' if len(options)==1 else 'ambiguous_geometric_candidates')
        records.append(dict(event, category=category, candidateCount=len(options), candidates=options))
    return {'runId':run.get('id'), 'sessionId':run.get('sessionId'),
            'sourceSignature':run.get('sourceSignature'),
            'scope':'Offline geometric evidence only; no identity, accuracy, filtering or new boxes',
            'policy':{'maxSizeRatio':2,'maxAdjacentCenterDisplacementInBoxSizes':3,
                      'maxInterpolatedCenterErrorInBoxSizes':.5,'usesFutureFrame':True},
            'summary':{key:sum(r['category']==key for r in records) for key in
                       ('no_geometric_support','single_geometric_candidate','ambiguous_geometric_candidates')},
            'events':records}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    result=diagnose(json.loads(args.run.read_text(encoding='utf-8')))
    write_json(args.output,result)
    print(json.dumps(result['summary']))


if __name__=='__main__':main()
