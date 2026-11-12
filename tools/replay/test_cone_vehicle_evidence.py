import unittest
from cone_vehicle_evidence import assess
class EvidenceTest(unittest.TestCase):
    def test_foreground_cone_not_deleted(self):
        r=assess([.4,.4,.5,.6],[dict(classId=2,box=[.2,.2,.8,.8])]);self.assertEqual(r['status'],'vehicle_overlap');self.assertEqual(r['decision'],'retain_candidate')
    def test_small_cone_coverage_not_iou(self):
        self.assertAlmostEqual(assess([.4,.4,.41,.41],[dict(classId=2,box=[.1,.1,.9,.9])])['maxConeCoverage'],1)
    def test_no_vehicle_not_verified_cone(self):
        self.assertEqual(assess([.1,.1,.2,.2],[])['status'],'no_detected_overlap')
    def test_ignore_light_and_invalid_vehicle(self):
        self.assertEqual(assess([.1,.1,.2,.2],[dict(classId=9,box=[0,0,1,1]),dict(classId=2,box=[0,0,0,0])])['maxConeCoverage'],0)
    def test_invalid_cone(self):
        self.assertEqual(assess([0,0,float('nan'),1],[])['status'],'invalid_box')
if __name__=='__main__':unittest.main()
