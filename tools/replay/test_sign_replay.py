import unittest
from sign_replay import timeline,read
from test_group_sign_observations import obs


class ReplayTests(unittest.TestCase):
    def test_prefix_does_not_use_future(self):
        result=timeline([obs(1),obs(1.5),obs(2)])
        self.assertEqual([s['items'][0]['count'] for s in result],[1,2,3])

    def test_unknown_removes_current_evidence(self):
        result=timeline([obs(1),obs(1.2,None)])
        self.assertEqual(result[-1]['items'],[])

    def test_supplement_is_not_copied_from_future(self):
        a,b=obs(1),obs(1.5)
        b['supplementEvidence']=[{'readings':[{'text':'出口','score':.99,'integerReading':None}]}]
        result=timeline([a,b])
        self.assertEqual(result[0]['items'][0]['supplementText'],[])
        self.assertEqual(result[1]['items'][0]['supplementText'],['出口'])

    def test_unregistered_session_empty(self):
        self.assertEqual(read('.', 'unregistered')['snapshots'],[])


if __name__=='__main__':unittest.main()
