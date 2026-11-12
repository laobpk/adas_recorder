import copy
import unittest
from audit_low_score_vehicles import candidates,sample


class LowScoreTests(unittest.TestCase):
    def test_boundary_and_class(self):
        objects=[{'classId':c,'score':s,'box':[.1,.1,.2,.2]} for c,s in [(2,.35),(7,.3999),(2,.4),(0,.36)]]
        run={'status':'complete','params':{'threshold':.35},'frames':[{'time':1,'objects':objects}]}
        before=copy.deepcopy(run)
        self.assertEqual([r['objectIndex'] for r in candidates(run)],[0,1])
        self.assertEqual(run,before)

    def test_unavailable_band(self):
        with self.assertRaises(ValueError):candidates({'status':'complete','params':{'threshold':.5}})

    def test_balanced_unique_selection(self):
        chosen=sample(list(range(100)),9)
        self.assertEqual((chosen[0],chosen[-1]),(0,99))
        self.assertEqual(len(set(chosen)),9)

    def test_empty_and_single(self):
        self.assertEqual(sample([]),[])
        self.assertEqual(sample([1,2],1),[1])
        with self.assertRaises(ValueError):sample([],0)


if __name__=='__main__':unittest.main()
