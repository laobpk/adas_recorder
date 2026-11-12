"""Attach verified sidecar IDs to a new prediction artifact without changing original data."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import uuid


def attach(run,sidecar):
    if (run.get('status')!='complete' or run.get('postprocess') or run.get('trackingPolicy') or
            sidecar.get('parentRunId')!=run['id'] or sidecar.get('sourceSignature')!=run['sourceSignature'] or
            sidecar.get('sessionId')!=run['sessionId'] or len(run['frames'])!=len(sidecar['frames'])):
        raise ValueError('Incompatible source/sidecar')
    result=copy.deepcopy(run)
    for frame,row in zip(result['frames'],sidecar['frames']):
        expected=[i for i,o in enumerate(frame['objects']) if o['classId'] in (2,5,7)]
        if frame['time']!=row['time'] or expected!=[v['objectIndex'] for v in row['vehicles']]:
            raise ValueError('Frame or observation mismatch')
        ids=set()
        for v in row['vehicles']:
            identifier=v['trackId']
            if identifier is not None:
                if not isinstance(identifier,str) or not re.fullmatch(r'\d+:\d+',identifier) or identifier in ids:
                    raise ValueError('Invalid or duplicate ID')
                ids.add(identifier)
            frame['objects'][v['objectIndex']]['trackId']=identifier
    result.update(id=str(uuid.uuid4()),parentRunId=run['id'],createdAt=datetime.now(timezone.utc).isoformat(),
                  trackingPolicy={'scope':'Experimental identity; unassigned detections retained; no added boxes',
                                  'library':sidecar['library'],'version':sidecar['version'],
                                  'parameters':sidecar['policy'],'adapter':sidecar.get('adapter'),
                                  'sourceInputSha256':sidecar['inputJsonSha256']})
    return result


def main():
    from perception import write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('sidecar',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes();side=args.sidecar.read_bytes()
    sidecar=json.loads(side)
    if sidecar['inputJsonSha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Input hash mismatch')
    result=attach(json.loads(raw),sidecar)
    result['trackingPolicy']['sidecarSha256']=hashlib.sha256(side).hexdigest()
    write_json(args.output,result)
    print(json.dumps({'id':result['id'],'session':result['sessionId'],'frames':len(result['frames'])}))


if __name__=='__main__':main()
