"""Paired tracking comparison on exactly shared detector frames, not identity accuracy."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import uuid
from datetime import datetime, timezone


def subsample(run):
    if run.get('status')!='complete' or run['params']['fps']!=15 or not run['frames']:
        raise ValueError('Completed nonempty 15 fps input required')
    times=[f['time'] for f in run['frames']]
    if any(not math.isfinite(t) for t in times) or any(b<=a for a,b in zip(times,times[1:])):
        raise ValueError('Invalid timestamps')
    result=copy.deepcopy(run)
    result.update(id=str(uuid.uuid4()),parentRunId=run['id'],frames=[],
                  createdAt=datetime.now(timezone.utc).isoformat())
    result['params']['fps']=5
    origin=run['params']['start']
    index=0
    for frame in run['frames']:
        if frame['time']+1e-5 < origin+index/5:
            continue
        result['frames'].append(copy.deepcopy(frame))
        index=max(index+1,math.floor((frame['time']-origin)*5)+1)
    result['processedFrames']=len(result['frames'])
    result['objectCount']=sum(len(f['objects']) for f in result['frames'])
    if 'framesWithLaneCandidates' in result:
        result['framesWithLaneCandidates']=sum(bool(f.get('lanes')) for f in result['frames'])
    result['elapsedSeconds']=None
    result['samplingExperiment']={'method':'5 fps schedule from exact dense frames',
                                  'detectorReexecuted':False,'sourceFps':15}
    return result


def compare(dense, sparse, dense_tracks, sparse_tracks):
    if dense['sourceSignature']!=sparse['sourceSignature'] or sparse['parentRunId']!=dense['id']:
        raise ValueError('Unpaired sources')
    for run,side in ((dense,dense_tracks),(sparse,sparse_tracks)):
        if side['parentRunId']!=run['id'] or len(side['frames'])!=len(run['frames']):
            raise ValueError('Wrong tracking sidecar')
        for frame,row in zip(run['frames'],side['frames']):
            expected=[i for i,o in enumerate(frame['objects']) if o['classId'] in (2,5,7)]
            if row['time']!=frame['time'] or [v['objectIndex'] for v in row['vehicles']]!=expected:
                raise ValueError('Sidecar observations differ')
    lookup={f['time']:(f,t) for f,t in zip(dense['frames'],dense_tracks['frames'])}
    totals={key:0 for key in ('bothAssigned','denseOnlyAssigned','sparseOnlyAssigned','neitherAssigned')}
    changes=[]
    for frame,row in zip(sparse['frames'],sparse_tracks['frames']):
        original,other=lookup[frame['time']]
        if original!=frame:raise ValueError('Shared frame predictions changed')
        ids={v['objectIndex']:v['trackId'] for v in other['vehicles']}
        for vehicle in row['vehicles']:
            a,b=ids[vehicle['objectIndex']],vehicle['trackId']
            key=('bothAssigned' if a and b else 'denseOnlyAssigned' if a else
                 'sparseOnlyAssigned' if b else 'neitherAssigned')
            totals[key]+=1
            if bool(a)!=bool(b):
                changes.append({'time':frame['time'],'objectIndex':vehicle['objectIndex'],
                                'denseTrackId':a,'sparseTrackId':b,'box':frame['objects'][vehicle['objectIndex']]['box']})
    return {'scope':'Assignment presence on identical detections; IDs not comparable across runs; not accuracy',
            'sharedFrames':len(sparse['frames']),'counts':totals,'changes':changes,
            'denseSummary':dense_tracks['summary'],'sparseSummary':sparse_tracks['summary']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['prepare','compare'])
    parser.add_argument('output',type=Path)
    parser.add_argument('inputs',type=Path,nargs='+')
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=[p.read_bytes() for p in args.inputs]
    data=[json.loads(r) for r in raw]
    if args.mode=='prepare':
        if len(data)!=1:raise ValueError('One input required')
        result=subsample(data[0])
    else:
        if len(data)!=4:raise ValueError('Dense, sparse and corresponding sidecars required')
        for i in (0,1):
            if hashlib.sha256(raw[i]).hexdigest()!=data[i+2]['inputJsonSha256']:
                raise ValueError('Sidecar input hash mismatch')
        result=compare(*data)
    result['inputHashes']=[hashlib.sha256(r).hexdigest() for r in raw]
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,indent=2,ensure_ascii=False,allow_nan=False)
    print(json.dumps(result.get('counts',{'frames':result.get('processedFrames')})))


if __name__=='__main__':main()
