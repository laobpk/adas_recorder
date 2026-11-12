import unittest
import numpy as np
import supervision as sv
from tracking_source_adapter import SourceByteTrack


def detections(boxes,scores=None):
    return sv.Detections(xyxy=np.array(boxes,dtype=np.float32).reshape(-1,4),
                         confidence=np.array(scores if scores is not None else [.9]*len(boxes),dtype=np.float32),
                         data={'sourceIndex':np.arange(len(boxes))})


class AdapterTests(unittest.TestCase):
    def test_internal_state_equal(self):
        a,b=sv.ByteTrack(frame_rate=15),SourceByteTrack(frame_rate=15)
        for i in range(30):
            boxes=[[0,30,10+i*5,150],[300+i,40,340+i,100]] if i!=12 else []
            d=detections(boxes)
            a.update_with_detections(d)
            result=b.update_with_detections(d)
            for field in ('tracked_tracks','lost_tracks','removed_tracks'):
                left,right=getattr(a,field),getattr(b,field)
                self.assertEqual(len(left),len(right))
                for x,y in zip(left,right):
                    self.assertEqual((x.internal_track_id,x.external_track_id,x.state,x.is_activated),
                                     (y.internal_track_id,y.external_track_id,y.state,y.is_activated))
                    np.testing.assert_array_equal(x.mean,y.mean)
                    np.testing.assert_array_equal(x.covariance,y.covariance)
            self.assertEqual(len(result.tracker_id),len(set(result.tracker_id)))
            if not boxes:self.assertEqual(len(result),0)

    def test_row_reordering(self):
        t=SourceByteTrack()
        first=t.update_with_detections(detections([[0,0,20,20],[100,0,120,20]]))
        second=t.update_with_detections(detections([[100,0,120,20],[0,0,20,20]]))
        self.assertEqual(first.tracker_id.tolist(),second.tracker_id[::-1].tolist())

    def test_low_score_stage(self):
        t=SourceByteTrack()
        first=t.update_with_detections(detections([[0,0,20,20]]))
        second=t.update_with_detections(detections([[0,0,20,20]],[.2]))
        self.assertEqual(first.tracker_id.tolist(),second.tracker_id.tolist())

    def test_duplicate_boxes_unique_rows(self):
        t=SourceByteTrack()
        result=t.update_with_detections(detections([[0,0,20,20],[0,0,20,20]]))
        self.assertEqual(result.data['sourceIndex'].tolist(),[0,1])
        self.assertEqual(len(set(result.tracker_id)),2)

    def test_lost_reactivation(self):
        t=SourceByteTrack()
        first=t.update_with_detections(detections([[0,0,20,20]]))
        t.update_with_detections(detections([]))
        result=t.update_with_detections(detections([[0,0,20,20]]))
        self.assertEqual(first.tracker_id.tolist(),result.tracker_id.tolist())

    def test_original_library_unmodified(self):
        import supervision.tracker.byte_tracker.core as core
        from supervision.tracker.byte_tracker.single_object_track import STrack
        SourceByteTrack()
        self.assertIs(core.STrack,STrack)


if __name__=='__main__':unittest.main()
