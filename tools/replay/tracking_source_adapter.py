"""Pinned ByteTrack provenance adapter; original association and Kalman updates unchanged."""
from collections import deque
import hashlib
import inspect
from pathlib import Path
from types import FunctionType, MethodType

import numpy as np
import supervision as sv
from supervision.tracker.byte_tracker.single_object_track import STrack


HASHES = {
    'core.py':'865aa9233c62230ba099c062c01e5fa549b1376539d6d0880c13a7736a8032be',
    'single_object_track.py':'6f327af8753790d3ead115f69b2a5e1eb9e96589c5146437ef0b6ae98eb91d03',
}


class SourceByteTrack(sv.ByteTrack):
    """Retain the detection row selected internally instead of matching smoothed boxes again."""
    def __init__(self, **kwargs):
        if sv.__version__ != '0.26.1':raise RuntimeError('Pinned supervision version required')
        for cls in (sv.ByteTrack,STrack):
            path=Path(inspect.getfile(cls))
            if hashlib.sha256(path.read_bytes()).hexdigest()!=HASHES[path.name]:
                raise RuntimeError('Tracking source changed; revalidate adapter')
        super().__init__(**kwargs)
        pending=deque()
        self._pending=pending

        class SourceTrack(STrack):
            def __init__(self,*args,**options):
                super().__init__(*args,**options)
                self.source_index=pending.popleft()
                self.source_frame=-1

            def activate(self,kalman_filter,frame_id):
                super().activate(kalman_filter,frame_id)
                self.source_frame=frame_id

            def update(self,new_track,frame_id):
                super().update(new_track,frame_id)
                self.source_index=new_track.source_index
                self.source_frame=frame_id

            def re_activate(self,new_track,frame_id):
                super().re_activate(new_track,frame_id)
                self.source_index=new_track.source_index
                self.source_frame=frame_id

        # Clone only this instance's function globals; never patch library modules.
        original=sv.ByteTrack.update_with_tensors
        namespace=dict(original.__globals__,STrack=SourceTrack)
        bound=FunctionType(original.__code__,namespace,original.__name__,original.__defaults__,original.__closure__)
        self._update_original=MethodType(bound,self)

    def update_with_detections(self,detections):
        scores=detections.confidence
        if scores is None:raise ValueError('Confidence required')
        high=np.flatnonzero(scores>self.track_activation_threshold)
        low=np.flatnonzero((scores>.1)&(scores<self.track_activation_threshold))
        self._pending.extend(map(int,np.concatenate((high,low))))
        tensors=np.column_stack((detections.xyxy,scores))
        try:
            tracks=self._update_original(tensors)
            if self._pending:raise RuntimeError('Unconsumed detection provenance')
        finally:
            self._pending.clear()
        pairs=sorted((t.source_index,int(t.external_track_id)) for t in tracks
                     if t.source_frame==self.frame_id)
        indices=[i for i,_ in pairs]
        ids=[identifier for _,identifier in pairs]
        if len(set(indices))!=len(indices) or len(set(ids))!=len(ids):
            raise RuntimeError('Nonunique internal provenance')
        result=detections[np.array(indices,dtype=int)]
        result.tracker_id=np.array(ids,dtype=int)
        return result
