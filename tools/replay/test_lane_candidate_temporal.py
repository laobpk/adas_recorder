import unittest
from lane_candidate_temporal import compare
class TemporalTests(unittest.TestCase):
 def line(self,x):return dict(slope=0,intercept=x,yMin=.5,yMax=.8)
 def test_unique_agreement(self):
  self.assertEqual(len(compare([self.line(.3)],[self.line(.31)],1)['matches']),1)
 def test_ambiguity_not_greedy(self):
  r=compare([self.line(.3)],[self.line(.29),self.line(.31)],1)
  self.assertFalse(r['matches']);self.assertEqual(len(r['ambiguousEdges']),2)
 def test_expired_and_empty(self):
  self.assertEqual(compare([self.line(.3)],[self.line(.3)],2)['status'],'unknown')
  r=compare([self.line(.3)],[],1);self.assertEqual(r['matches'],[])
 def test_changed_line_not_propagated(self):
  r=compare([self.line(.3)],[self.line(.5)],1)
  self.assertEqual(r['matches'],[]);self.assertEqual(r['unmatchedCurrent'],[0])
if __name__=='__main__':unittest.main()
