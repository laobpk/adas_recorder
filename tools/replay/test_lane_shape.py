import copy
import unittest
from lane_relation import describe,shape_evidence


class ShapeTests(unittest.TestCase):
    def test_long_narrow(self):
        self.assertTrue(shape_evidence([[.2,.4],[.21,.4],[.21,.8],[.2,.8]])['accepted'])
    def test_short_marking(self):
        self.assertIn('short_vertical_support',shape_evidence([[.2,.6],[.21,.6],[.21,.7],[.2,.7]])['reasons'])
    def test_wide(self):
        self.assertIn('wide_section',shape_evidence([[.2,.4],[.3,.4],[.3,.8],[.2,.8]])['reasons'])
    def test_branch(self):
        polygon=[[.2,.4],[.21,.4],[.21,.7],[.24,.7],[.24,.4],[.25,.4],[.25,.8],[.2,.8]]
        self.assertIn('branch_or_gap',shape_evidence(polygon)['reasons'])
    def test_rejected_pair_not_replaced(self):
        # The short nearest left candidate must not silently switch to the farther one.
        s=dict(status='observed',sourceTime=1,frame=dict(objects=[dict(classId=2,box=[.4,.5,.6,.7])],lanes=[
            [[.29,.65],[.3,.65],[.3,.76],[.29,.76]],
            [[.7,.45],[.71,.45],[.71,.85],[.7,.85]],
            [[.1,.45],[.11,.45],[.11,.85],[.1,.85]]]))
        old=copy.deepcopy(s)
        self.assertEqual(describe(s)['items'][0]['relation'],'inside_pair')
        new=describe(s,shape_gate=True)['items'][0]
        self.assertEqual(new['relation'],'unknown');self.assertEqual(new['rejectedPair']['polygonIds'],[0,1])
        self.assertEqual(s,old)

if __name__=='__main__':unittest.main()
