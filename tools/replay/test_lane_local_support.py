import copy
import unittest
from lane_local_support import describe


def scene(left=None):
    return dict(status='observed',sourceTime=1,frame=dict(objects=[dict(classId=2,box=[.4,.45,.6,.65])],lanes=[
        left or [[.29,.4],[.3,.4],[.3,.85],[.29,.85]],
        [[.7,.4],[.71,.4],[.71,.85],[.7,.85]]]))


class LocalSupportTests(unittest.TestCase):
    def test_straight_and_immutable(self):
        s=scene();before=copy.deepcopy(s);r=describe(s)['items'][0]
        self.assertEqual(r['status'],'supported');self.assertEqual(r['egoLane'],'unknown');self.assertEqual(s,before)

    def test_remote_branch_does_not_remove_local_evidence(self):
        s=scene([[.29,.4],[.34,.4],[.34,.5],[.3,.5],[.3,.85],[.29,.85]])
        r=describe(s)['items'][0]
        self.assertEqual(r['status'],'supported')
        self.assertFalse(r['sides'][0]['globalShape']['accepted'])

    def test_short_visible_piece_has_no_extrapolation(self):
        s=scene([[.29,.63],[.3,.63],[.3,.75],[.29,.75]])
        r=describe(s)['items'][0];self.assertEqual(r['status'],'unknown')
        self.assertIn('missing_or_multiple_sections',r['sides'][0]['reasons'])

    def test_arrow_stem_is_not_semantic_confirmation(self):
        # A long narrow arrow stem can satisfy geometry. Preserve the warning and unknown lane.
        s=scene([[.29,.58],[.3,.58],[.3,.75],[.29,.75]])
        r=describe(s);self.assertEqual(r['items'][0]['status'],'supported')
        self.assertEqual(r['items'][0]['egoLane'],'unknown');self.assertIn('arrow',r['meaning'])

    def test_missing_and_invalid(self):
        self.assertEqual(describe(dict(status='unknown',reason='expired'))['items'],[])
        s=scene();s['frame']['lanes']=[];self.assertEqual(describe(s)['items'][0]['reason'],'existing_pair_missing')
        s=scene();s['frame']['lanes'][0][0]=[float('nan'),.4]
        with self.assertRaises(ValueError):describe(s)


if __name__=='__main__':unittest.main()
