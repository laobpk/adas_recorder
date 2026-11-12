import unittest
from cone_lane_pairs import describe
class PairRelationTests(unittest.TestCase):
 def lines(self,*xs):return [dict(slope=0,intercept=x,yMin=.5,yMax=.8) for x in xs]
 def test_consistent_but_not_ego(self):
  r=describe([.1,.4,.2,.6],self.lines(.3,.7));self.assertEqual(r['relation'],'left_of_pair');self.assertEqual(r['egoLane'],'unknown')
 def test_competing_pairs(self):
  r=describe([.4,.4,.45,.6],self.lines(.3,.5,.7));self.assertEqual(r['status'],'ambiguous');self.assertEqual(r['relation'],'unknown')
 def test_no_extrapolation_or_single_boundary(self):
  self.assertEqual(describe([.4,.4,.5,.9],self.lines(.3,.7))['status'],'unknown')
  self.assertEqual(describe([.4,.4,.5,.6],self.lines(.3))['status'],'unknown')
 def test_duplicates_are_not_a_corridor(self):
  self.assertEqual(describe([.4,.4,.5,.6],self.lines(.3,.31))['status'],'unknown')
if __name__=='__main__':unittest.main()
