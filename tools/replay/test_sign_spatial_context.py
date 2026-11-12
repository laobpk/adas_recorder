import copy
import unittest
from sign_spatial_context import spatial_context,dual_branch_note


class SpatialTests(unittest.TestCase):
    def rows(self):
        return [dict(sessionId='s',time=1,rgbSha256='abc',reason='joint_candidate',value=v,boxes=[box])
                for v,box in [(80,[.3,.2,.34,.24]),(40,[.6,.21,.64,.25])]]
    def test_geometry(self):
        r=spatial_context(self.rows());p=r['pairs'][0]
        self.assertAlmostEqual(p['deltaX'],.3);self.assertAlmostEqual(p['deltaY'],.01)
        self.assertAlmostEqual(p['absoluteDeltaYInMeanHeights'],.25)
        self.assertIsNone(r['effectiveSpeedLimitKmh'])
    def test_order_and_input(self):
        rows=self.rows()[::-1];old=copy.deepcopy(rows)
        self.assertEqual(spatial_context(rows)['pairs'][0]['leftValue'],80);self.assertEqual(rows,old)
    def test_missing_no_pair(self):
        self.assertEqual(spatial_context(self.rows()[:1])['pairs'],[])
        self.assertEqual(spatial_context([])['observations'],[])
    def test_conflict_not_resolved_by_center(self):
        rows=self.rows();rows[0]['reason']='type_conflict'
        self.assertEqual(len(spatial_context(rows)['observations']),1)
    def test_mixed_frame_rejected(self):
        for key,val in [('time',2),('sessionId','b'),('rgbSha256','other')]:
            rows=self.rows();rows[1][key]=val
            with self.assertRaises(ValueError):spatial_context(rows)
    def test_note_is_user_context(self):
        r=dual_branch_note();self.assertEqual(r['source'],'user');self.assertIsNone(r['effectiveSpeedLimitKmh'])

if __name__=='__main__':unittest.main()
