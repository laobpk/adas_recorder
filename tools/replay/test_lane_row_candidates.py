import unittest
from lane_row_candidates import candidates, pair_diagnostics
class CandidateTests(unittest.TestCase):
 def record(self):
  return {'laneRows':[{'y':y,'runs':[[.5-.3*y-.005,.5-.3*y+.005],[.5+.3*y-.005,.5+.3*y+.005]]} for y in [.5,.55,.6,.65,.7,.75,.8]]}
 def test_two_boundaries_without_ego_assignment(self):
  r=candidates(self.record());self.assertEqual(len(r['candidates']),2);self.assertEqual(r['egoLane'],'unknown')
  self.assertTrue(all(l['support']==7 for l in r['candidates']))
 def test_complexity_limit_does_not_truncate_into_false_boundary(self):
  r={'laneRows':[{'y':.5+i*.05,'runs':[[j/32+.001,j/32+.01] for j in range(32)]} for i in range(9)]}
  result=candidates(r)
  self.assertEqual(result['reason'],'candidate_work_limit');self.assertEqual(result['candidates'],[])
  self.assertEqual(result['observedCount'],288)
 def test_candidate_expansion_limit_returns_no_partial_answer(self):
  r={'laneRows':[{'y':.45+i*.06,'runs':[[j/8+.001,j/8+.008] for j in range(8)]} for i in range(8)]}
  result=candidates(r)
  self.assertEqual(result['limitStage'],'candidates');self.assertEqual(result['candidates'],[])
 def test_parameters_rejected(self):
  for kw in ({'min_rows':1},{'min_span':0},{'tolerance':float('nan')},{'min_rows':True}):
   with self.assertRaises(ValueError):candidates(self.record(),**kw)
 def test_sparse_and_empty(self):
  r=self.record();r['laneRows']=r['laneRows'][:3];self.assertEqual(candidates(r)['candidates'],[])
  self.assertEqual(candidates({})['candidates'],[])
 def test_extra_boundary_retained(self):
  r=self.record()
  for row in r['laneRows']:row['runs'].append([.94,.95])
  self.assertEqual(len(candidates(r)['candidates']),3)
 def test_wide_marking_not_a_narrow_candidate(self):
  r=self.record()
  for row in r['laneRows']:row['runs']=[[.1,.9]]
  self.assertEqual(candidates(r)['candidates'],[])
class PairTests(unittest.TestCase):
 def line(self,m,b,lo=.5,hi=.8):return dict(slope=m,intercept=b,yMin=lo,yMax=hi)
 def test_duplicate_and_separated(self):
  r=pair_diagnostics([self.line(0,.3),self.line(0,.31),self.line(0,.7)])
  self.assertEqual([x['relation'] for x in r],['near_duplicate','separated','separated'])
 def test_crossing_only_inside_common_support(self):
  self.assertEqual(pair_diagnostics([self.line(1,0),self.line(-1,1.3)])[0]['relation'],'crossing')
  self.assertEqual(pair_diagnostics([self.line(1,0),self.line(-1,.6)])[0]['relation'],'separated')
 def test_insufficient_overlap(self):
  self.assertEqual(pair_diagnostics([self.line(0,.3,.5,.6),self.line(0,.3,.7,.8)])[0]['relation'],'insufficient_common_support')
if __name__=='__main__':unittest.main()
