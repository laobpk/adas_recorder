import copy
import unittest
from run_scene_regression import compare

class RegressionTests(unittest.TestCase):
    def test_detects_output_and_alignment_changes(self):
        a={'frames':[dict(time=1,objects=[],lanes=[],lanePixelFraction=0,attentionEvidence=dict(sourceTime=1,items=[]))]}
        self.assertTrue(compare(a,a)['passed'])
        for key,value in [('time',2),('objects',[{}]),('attentionEvidence',dict(sourceTime=0,items=[]))]:
            b=copy.deepcopy(a);b['frames'][0][key]=value
            self.assertFalse(compare(a,b)['passed'])
        self.assertFalse(compare(a,{'frames':[]})['passed'])

if __name__=='__main__': unittest.main()
