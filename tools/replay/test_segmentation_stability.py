import unittest
from segmentation_stability import compare,raster


class StabilityTests(unittest.TestCase):
    def test_empty_is_not_perfect(self):
        r=compare(dict(time=0,lanes=[]),dict(time=.2,lanes=[]))
        self.assertIsNone(r['lane']['iou']);self.assertEqual(r['road']['reason'],'missing_output')
    def test_identical_and_disjoint(self):
        p=[[.1,.2],[.2,.2],[.2,.8],[.1,.8]]
        q=[[.7,.2],[.8,.2],[.8,.8],[.7,.8]]
        self.assertEqual(compare(dict(time=0,lanes=[p]),dict(time=.2,lanes=[p]))['lane']['iou'],1)
        self.assertEqual(compare(dict(time=0,lanes=[p]),dict(time=.2,lanes=[q]))['lane']['iou'],0)
    def test_gap_first_and_order(self):
        self.assertEqual(compare(None,dict(time=1))['reason'],'first_sample')
        for t in [0,-1,.5]:self.assertEqual(compare(dict(time=0),dict(time=t))['status'],'unknown')
    def test_hole_and_invalid(self):
        outer=[[.1,.1],[.9,.1],[.9,.9],[.1,.9]];inner=[[.4,.4],[.6,.4],[.6,.6],[.4,.6]]
        self.assertEqual(raster([outer,inner],holes=True)[90,160],0)
        self.assertEqual(raster([outer,inner])[90,160],1)
        with self.assertRaises(ValueError):raster([[[2,0],[0,1],[1,1]]])


if __name__=='__main__':unittest.main()
