import unittest
from signal_merge import merge

def c(source,box=None,time=1,session='s'):
    return dict(source=source,box=box or [.1,.1,.2,.2],score=.7,time=time,session=session)

class MergeTest(unittest.TestCase):
    def test_pair_and_preserve(self):
        result=merge([c('baseline'),c('roi'),c('roi',[.3,.1,.4,.2])])
        self.assertEqual(sorted(len(r['members']) for r in result),[1,2])
        self.assertTrue(all(r['applicability']=='unknown' for r in result))
    def test_no_cross_time_source_or_session(self):
        self.assertEqual(len(merge([c('baseline'),c('baseline'),c('roi',time=2),c('roi',session='other')])),4)
    def test_one_to_one(self):
        self.assertEqual(len(merge([c('baseline'),c('roi'),c('roi')])),2)
    def test_adjacent_and_invalid(self):
        self.assertEqual(len(merge([c('baseline'),c('roi',[.21,.1,.3,.2])])),2)
        with self.assertRaises(ValueError):merge([c('roi',[0,0,float('nan'),1])])

if __name__=='__main__':unittest.main()
