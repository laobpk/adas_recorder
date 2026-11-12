"""Verify identical internal ByteTrack states on a real sequence and report output differences."""
import argparse
import hashlib
import json
from pathlib import Path
import supervision as sv
from tracking_source_adapter import SourceByteTrack
from run_tracking import track


def verified(run):
    snapshots=[]
    def snapshot(tracker):
        rows=[]
        for field in ('tracked_tracks','lost_tracks','removed_tracks'):
            rows.append((field,[(t.internal_track_id,t.external_track_id,t.state.value,
                                t.frame_id,t.is_activated,t.score.item() if hasattr(t.score,'item') else t.score,
                                t.mean.tolist(),t.covariance.tolist()) for t in getattr(tracker,field)]))
        return rows
    class Original(sv.ByteTrack):
        def update_with_detections(self,detections):
            result=super().update_with_detections(detections)
            snapshots.append(snapshot(self))
            return result
    index=0
    class Adapted(SourceByteTrack):
        def update_with_detections(self,detections):
            nonlocal index
            result=super().update_with_detections(detections)
            if snapshot(self)!=snapshots[index]:raise AssertionError(f'Internal state changed at frame {index}')
            index+=1
            return result
    original=track(run,tracker_factory=Original)
    adapted=track(run,tracker_factory=Adapted)
    if index!=len(snapshots):raise AssertionError('Missing frames')
    counts={'added':0,'removed':0,'differentId':0,'same':0}
    changes=[]
    for before,after in zip(original['frames'],adapted['frames']):
        if before['time']!=after['time']:raise AssertionError('Time changed')
        if len(before['vehicles'])!=len(after['vehicles']):raise AssertionError('Detection count changed')
        for left,right in zip(before['vehicles'],after['vehicles']):
            if left['objectIndex']!=right['objectIndex']:raise AssertionError('Original index changed')
            a,b=left['trackId'],right['trackId']
            kind='same' if a==b else 'added' if a is None else 'removed' if b is None else 'differentId'
            counts[kind]+=1
            if kind!='same':changes.append({'time':before['time'],'objectIndex':left['objectIndex'],
                                            'before':a,'after':b,'kind':kind})
    return {'framesVerified':index,'internalStatesExactlyEqual':True,'counts':counts,'changes':changes,
            'scope':'Implementation equivalence, not accuracy or identity verification'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes()
    result=verified(json.loads(raw))
    result['inputSha256']=hashlib.sha256(raw).hexdigest()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
    print(json.dumps({'frames':result['framesVerified'],'counts':result['counts']}))


if __name__=='__main__':main()
