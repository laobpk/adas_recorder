import copy
import unittest
from near_lane_corridor import relation

class RelationSupportTests(unittest.TestCase):
    def setUp(self):
        self.c={side:dict(slope=0,intercept=x,yMin=.5,yMax=.75) for side,x in [('left',.3),('right',.7)]}
    def test_supported_pair(self):
        for box,expected in [([.4,.4,.6,.6],'inside'),([.1,.4,.2,.6],'left'),([.8,.4,.9,.6],'right')]:
            self.assertEqual(relation(box,self.c),expected)
    def test_outside_band_is_not_clamped(self):
        self.assertEqual(relation([.4,.4,.6,.9],self.c),'unknown')
    def test_both_lines_need_observation_at_bottom(self):
        self.c['right']['yMax']=.55
        self.assertEqual(relation([.4,.4,.6,.6],self.c),'unknown')
    def test_crossed_missing_and_nonfinite(self):
        for change in ({'intercept':.2},{'yMin':None},{'slope':float('nan')}):
            c=copy.deepcopy(self.c);c['right'].update(change)
            self.assertEqual(relation([.4,.4,.6,.6],c),'unknown')
    def test_invalid_box_rejected(self):
        with self.assertRaises(ValueError):relation([.7,.4,.2,.6],self.c)

if __name__=='__main__':unittest.main()
