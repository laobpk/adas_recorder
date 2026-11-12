"""Explain missing output IDs using retained internal provenance, not guessed identity."""
import argparse
import hashlib
import json
from pathlib import Path

from run_tracking import track
from tracking_source_adapter import SourceByteTrack
from trace_tracking_entry import iou


def category(current):
    if not current:return 'no_retained_current_association'
    if any(t['activated'] and t['state']=='tracked' for t in current):
        return 'unexpected_active_without_output'
    if any(t['state']=='tracked' and not t['activated'] for t in current):
        return 'awaiting_track_confirmation'
    return 'current_association_not_tracked'


def diagnose(run,side,changes):
    targets={}
    for c in changes:
        if c['sparseTrackId'] and not c['denseTrackId']:
            targets.setdefault(c['time'],[]).append(c)
    records=[]
    cursor=0
    class Diagnostic(SourceByteTrack):
        def update_with_detections(self,detections):
            nonlocal cursor
            frame=run['frames'][cursor]
            cursor+=1
            output=super().update_with_detections(detections)
            for change in targets.get(frame['time'],[]):
                local=list(detections.data['sourceIndex']).index(change['objectIndex'])
                current,overlapping=[],[]
                for state,tracks in (('tracked',self.tracked_tracks),('lost',self.lost_tracks),('removed',self.removed_tracks)):
                    for t in tracks:
                        row={'state':state,'activated':bool(t.is_activated),'id':int(t.external_track_id),
                             'sourceFrame':t.source_frame,'lastUpdateFrame':t.frame_id,
                             'sourceRow':t.source_index,'trackletLength':t.tracklet_len}
                        if t.source_frame==self.frame_id and t.source_index==local:current.append(row)
                        overlap=iou(detections.xyxy[local],t.tlbr)
                        if overlap>.1:overlapping.append(dict(row,iou=overlap))
                obj=frame['objects'][change['objectIndex']]
                records.append(dict(change,score=obj['score'],widthPixels=(obj['box'][2]-obj['box'][0])*run['imageSize'][0],
                                    category=category(current),currentAssociations=current,
                                    overlappingTracks=sorted(overlapping,key=lambda t:-t['iou'])))
            return output
    result=track(run,tracker_factory=Diagnostic)
    if result['frames']!=side['frames']:raise AssertionError('Diagnostic changed associations')
    if len(records)!=sum(map(len,targets.values())):raise ValueError('Missing target frame')
    return {'scope':'Retained tracker state only; no proof of vehicle identity or true misses',
            'framesUnchanged':True,'summary':{k:sum(r['category']==k for r in records) for k in sorted({r['category'] for r in records})},
            'records':records}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('sidecar',type=Path)
    parser.add_argument('comparison',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    raw=args.run.read_bytes();side_raw=args.sidecar.read_bytes();comparison_raw=args.comparison.read_bytes()
    run,side,comparison=json.loads(raw),json.loads(side_raw),json.loads(comparison_raw)
    if side['inputJsonSha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Sidecar input mismatch')
    if comparison['inputHashes'][0]!=hashlib.sha256(raw).hexdigest() or comparison['inputHashes'][2]!=hashlib.sha256(side_raw).hexdigest():
        raise ValueError('Comparison mismatch')
    result=diagnose(run,side,comparison['changes'])
    result['inputHashes']=[hashlib.sha256(r).hexdigest() for r in (raw,side_raw,comparison_raw)]
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2,allow_nan=False)
    print(json.dumps(result['summary']))


if __name__=='__main__':main()
