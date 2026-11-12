"""ByteTrack sidecar experiment: associate existing boxes without changing predictions."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import supervision as sv


VEHICLES = {2, 5, 7}


def validate(run):
    if run.get('status') != 'complete' or not run.get('frames'):
        raise ValueError('Nonempty completed run required')
    fps = run['params']['fps']
    if fps not in (2, 5, 10, 15):
        raise ValueError('Expected supported integer sample rate')
    width, height = run['imageSize']
    if not all(math.isfinite(x) and x > 0 for x in (width, height)):
        raise ValueError('Invalid image size')
    last = -math.inf
    for frame in run['frames']:
        time = frame['time']
        if not math.isfinite(time) or time <= last:
            raise ValueError('Timestamps must be finite and increasing')
        last = time
        for obj in frame['objects']:
            if obj['classId'] not in VEHICLES:
                continue
            a,b,c,d = obj['box']
            if not all(math.isfinite(x) for x in (a,b,c,d,obj['score'])):
                raise ValueError('Nonfinite detection')
            if not (0 <= a < c <= 1 and 0 <= b < d <= 1 and 0 <= obj['score'] <= 1):
                raise ValueError('Invalid detection')


def track(run, tracker_factory=sv.ByteTrack):
    validate(run)
    fps = int(run['params']['fps'])
    width,height = run['imageSize']
    policy = dict(track_activation_threshold=.25, lost_track_buffer=30,
                  minimum_matching_threshold=.8, frame_rate=fps, minimum_consecutive_frames=1)
    tracker = tracker_factory(**policy)
    frames, tracks = [], {}
    segment, previous = 0, None
    for index, frame in enumerate(run['frames']):
        reset = previous is not None and frame['time']-previous > 1.5/fps
        if reset:
            tracker = tracker_factory(**policy)
            segment += 1
        previous = frame['time']
        selected = [(i,o) for i,o in enumerate(frame['objects']) if o['classId'] in VEHICLES]
        boxes = np.array([o['box'] for _,o in selected],dtype=np.float32).reshape(-1,4)
        boxes *= np.array([width,height,width,height],dtype=np.float32)
        detections = sv.Detections(xyxy=boxes,
            confidence=np.array([o['score'] for _,o in selected],dtype=np.float32),
            class_id=np.full(len(selected),2,dtype=int),
            data={'sourceIndex':np.array([i for i,_ in selected],dtype=int)})
        associated = tracker.update_with_detections(detections)
        assigned = {}
        for source, identifier in zip(associated.data.get('sourceIndex',[]), associated.tracker_id):
            source, identifier = int(source), f'{segment}:{int(identifier)}'
            if source in assigned or identifier in assigned.values():
                raise ValueError('Nonunique assignment')
            assigned[source] = identifier
            tracks.setdefault(identifier,[]).append({'frameIndex':index,'time':frame['time'],'objectIndex':source})
        frames.append({'time':frame['time'],'segment':segment,'resetBeforeFrame':reset,
                       'vehicles':[{'objectIndex':i,'trackId':assigned.get(i)} for i,_ in selected]})
    total = sum(len(f['vehicles']) for f in frames)
    observations = sum(len(t) for t in tracks.values())
    gaps = sum(b['frameIndex']-a['frameIndex']>1 for t in tracks.values() for a,b in zip(t,t[1:]))
    return {'schemaVersion':1,'sessionId':run.get('sessionId'),'parentRunId':run.get('id'),
            'sourceSignature':run.get('sourceSignature'),'library':'supervision','version':sv.__version__,
            'policy':policy,'resetGapSeconds':1.5/fps,
            'scope':'Experimental IDs only; no added/removed boxes, no identity ground truth, no ReID',
            'limitations':'Input confidence already truncated; low-score ByteTrack stage cannot recover absent detections',
            'summary':{'vehicleObservations':total,'assignedObservations':observations,
                       'unassignedObservations':total-observations,'tracklets':len(tracks),
                       'trackletsWithAtLeast3Observations':sum(len(t)>=3 for t in tracks.values()),
                       'sameIdAcrossSampleGaps':gaps,'resets':segment},
            'frames':frames,'tracklets':tracks}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--source-association',action='store_true')
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes()
    factory=sv.ByteTrack
    if args.source_association:
        from tracking_source_adapter import SourceByteTrack, HASHES
        factory=SourceByteTrack
    result=track(json.loads(raw),tracker_factory=factory)
    if args.source_association:
        result['adapter']={'name':'internal-source-association-v1','librarySourceHashes':HASHES,
                           'scope':'Internal assignment provenance, not verified vehicle identity'}
    result['inputJsonSha256']=hashlib.sha256(raw).hexdigest()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps(result['summary']))


if __name__=='__main__':main()
