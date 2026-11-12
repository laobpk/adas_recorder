import unittest
from model_sign_proposals import uncovered


class ProposalTests(unittest.TestCase):
    def test_no_color_gate(self):
        obj=dict(box=[.1,.1,.2,.2],score=.4,modelClass='P-127')
        self.assertEqual(uncovered([obj],[]),[obj])

    def test_covered_and_duplicate_removed(self):
        obj=dict(box=[.1,.1,.2,.2],score=.4,modelClass='P-127')
        self.assertEqual(uncovered([obj],[obj['box']]),[])
        self.assertEqual(len(uncovered([obj,obj],[])),1)

    def test_wrong_class_and_low_score_excluded(self):
        obj=dict(box=[.1,.1,.2,.2],score=.4,modelClass='P-117')
        self.assertEqual(uncovered([obj,dict(obj,modelClass='P-127',score=.2)],[]),[])

    def test_distinct_signs_remain(self):
        obj=dict(box=[.1,.1,.2,.2],score=.4,modelClass='P-127')
        other=dict(obj,box=[.7,.1,.8,.2])
        self.assertEqual(len(uncovered([obj,other],[])),2)


if __name__=='__main__':unittest.main()
