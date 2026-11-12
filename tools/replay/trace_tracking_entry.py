"""Inspect frozen ByteTrack state for the known left-edge vehicle, without changing it."""
import argparse
import hashlib
import json
from pathlib import Path

import supervision as sv
from run_tracking import track


def iou(a,b):
    intersection=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection
    return float(intersection/union) if union>0 else 0.


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes();run=json.loads(raw)
    rows=[]
    class Trace(sv.ByteTrack):
        def update_with_detections(self,detections):
            result=super().update_with_detections(detections)
            frame=run['frames'][self.frame_id-1]
            if not 304 <= frame['time'] <= 305.8:return result
            for source,box,score in zip(detections.data['sourceIndex'],detections.xyxy,detections.confidence):
                if box[0]/run['imageSize'][0]>=.08 or (box[2]-box[0])/run['imageSize'][0]<=.08:continue
                candidates=[]
                for state,tracks in (('tracked',self.tracked_tracks),('lost',self.lost_tracks)):
                    for t in tracks:
                        overlap=iou(box,t.tlbr)
                        if overlap>0:
                            candidates.append({'state':state,'activated':bool(t.is_activated),
                                               'id':int(t.external_track_id),'iou':overlap,'box':t.tlbr.tolist()})
                assigned=[int(tid) for idx,tid in zip(result.data.get('sourceIndex',[]),result.tracker_id) if idx==source]
                rows.append({'time':frame['time'],'objectIndex':int(source),'score':float(score),
                             'returnedIds':assigned,'overlappingInternalTracks':sorted(candidates,key=lambda x:-x['iou'])})
            return result
    output=track(run,tracker_factory=Trace)
    # This diagnostic targets an uninterrupted clip; reset would invalidate self.frame_id indexing.
    if output['summary']['resets']:raise ValueError('Diagnostic requires uninterrupted clip')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump({'inputSha256':hashlib.sha256(raw).hexdigest(),'rows':rows,'trackingSummary':output['summary']},stream,indent=2,allow_nan=False)
    print(json.dumps({'rows':len(rows),'summary':output['summary']}))


if __name__=='__main__':main()
