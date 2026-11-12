import copy
import unittest
from causal_frames import CausalFrames


class CausalTests(unittest.TestCase):
    def setUp(self):
        self.run = dict(id='fixture', status='complete', sessionId='a',sourceSignature={'hash':'a'},
            params=dict(start=0,seconds=3), frames=[dict(time=1.,objects=[{'id':1}],lanes=[]),
                                                    dict(time=1.25,objects=[],lanes=[])])
        self.selector = CausalFrames(self.run,max_age_seconds=.5)

    def select(self,t):
        return self.selector.select(t,session_id='a',source_signature={'hash':'a'})

    def test_no_future(self):
        self.assertEqual(self.select(.99)['reason'],'no_past_sample')
        self.assertEqual(self.select(1.24)['sourceTime'],1.)
        self.assertEqual(self.select(1.25)['sourceTime'],1.25)

    def test_expiry(self):
        self.assertEqual(self.select(1.749)['status'],'observed')
        self.assertEqual(self.select(1.75)['reason'],'expired')

    def test_empty_is_observation_not_old_objects(self):
        self.assertEqual(self.select(1.25)['frame']['objects'],[])

    def test_rewind_no_hidden_state(self):
        before=self.select(1.1)
        self.select(2)
        self.assertEqual(before,self.select(1.1))

    def test_coverage(self):
        for t in (-1,3,4):self.assertEqual(self.select(t)['reason'],'outside_coverage')

    def test_source_mismatch(self):
        for sid,sig in [('b',{'hash':'a'}),('a',{'hash':'b'})]:
            r=self.selector.select(1.1,session_id=sid,source_signature=sig)
            self.assertEqual(r['reason'],'source_mismatch');self.assertIsNone(r['frame'])

    def test_missing_sample_does_not_bridge(self):
        del self.run['frames'][1]['objects']
        self.selector=CausalFrames(self.run,max_age_seconds=.5)
        self.assertEqual(self.select(1.3)['reason'],'incomplete_sample')

    def test_validation(self):
        for t in (float('nan'),float('inf'),True):
            with self.assertRaises(ValueError):self.select(t)
        for age in (0,-1,float('inf'),True):
            with self.assertRaises(ValueError):CausalFrames(self.run,max_age_seconds=age)
        for times in ([1,1],[1.25,1],[1,3],[1,float('nan')]):
            run=copy.deepcopy(self.run)
            for f,t in zip(run['frames'],times):f['time']=t
            with self.assertRaises(ValueError):CausalFrames(run,max_age_seconds=.5)

    def test_no_mutation(self):
        self.run['frames'][0]['objects'].clear()
        result=self.select(1.1);result['frame']['objects'].clear()
        self.assertEqual(len(self.select(1.1)['frame']['objects']),1)

    def test_empty_run(self):
        self.run['frames']=[]
        self.selector=CausalFrames(self.run,max_age_seconds=.5)
        self.assertEqual(self.select(1)['reason'],'no_past_sample')


if __name__=='__main__':unittest.main()
