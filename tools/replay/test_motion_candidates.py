import copy
import unittest
from audit_motion_candidates import diagnose


def fixture():
    return {'status':'complete','frames':[
        {'time':t,'objects':[{'classId':2,'score':.8,'box':[x,.4,x+.04,.45]}]}
        for t,x in [(0,.1),(.2,.15),(.4,.2)]]}


class MotionTests(unittest.TestCase):
    def test_translation_without_iou(self):
        run=fixture(); original=copy.deepcopy(run)
        result=diagnose(run)
        self.assertEqual(result['summary']['single_geometric_candidate'],1)
        self.assertEqual(run,original)

    def test_irregular_times(self):
        run=fixture();run['frames'][1]['time']=.1
        run['frames'][2]['time']=.3
        run['frames'][1]['objects'][0]['box']=[.133333,.4,.173333,.45]
        self.assertEqual(diagnose(run)['summary']['single_geometric_candidate'],1)

    def test_ambiguous(self):
        run=fixture();run['frames'][0]['objects']*=2
        self.assertEqual(diagnose(run)['summary']['ambiguous_geometric_candidates'],1)

    def test_no_evidence(self):
        run=fixture();run['frames'][0]['objects']=[]
        self.assertEqual(diagnose(run)['summary']['no_geometric_support'],1)

    def test_large_time_gap_excluded(self):
        run=fixture();run['frames'][2]['time']=1
        self.assertEqual(diagnose(run)['events'],[])

    def test_large_displacement_rejected(self):
        run=fixture();run['frames'][2]['objects'][0]['box']=[.8,.4,.84,.45]
        self.assertEqual(diagnose(run)['summary']['no_geometric_support'],1)

    def test_invalid_box_rejected(self):
        run=fixture();run['frames'][0]['objects'][0]['box']=[.1,.4,.1,.45]
        with self.assertRaises(ValueError):diagnose(run)


if __name__=='__main__':unittest.main()
