import unittest
import numpy as np
from audit_nov6_dense_support import measure
class DenseSupportTests(unittest.TestCase):
 def test_known_gap(self):
  mask=np.zeros((20,20),dtype=bool);mask[2:16,10]=True;mask[7:10,10]=False
  result=measure(mask,dict(slope=0,intercept=.5,yMin=.1,yMax=.75),radius=0)
  self.assertEqual(result['sampledRows'],14);self.assertEqual(result['supportedRows'],11);self.assertEqual(result['longestUnsupportedRows'],3)
 def test_does_not_wrap_outside_image(self):
  mask=np.ones((20,20),dtype=bool)
  result=measure(mask,dict(slope=0,intercept=-.2,yMin=.1,yMax=.75))
  self.assertEqual(result['supportedRows'],0)
if __name__=='__main__':unittest.main()
