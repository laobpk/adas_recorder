import unittest
import numpy as np
from attention_evidence import describe


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.s=dict(status='observed',sourceTime=1,frame=dict(objects=[dict(classId=2,box=[.4,.3,.6,.7])]))
        self.m=dict(time=1,data=np.zeros((360,640),np.uint8))

    def test_position_survives_missing_mask(self):
        for mask in (None,dict(time=2,data=self.m['data'])):
            x=describe(self.s,mask)['items'][0]
            self.assertEqual(x['imagePosition'],'center');self.assertEqual(x['roadSupport'],'unknown')

    def test_below_only_not_contact(self):
        self.m['data'][254:262]=1
        x=describe(self.s,self.m)['items'][0]
        self.assertEqual(x['roadSupport'],'below_only')
        self.assertLess(x['contact']['maskFraction'],.5)
        self.assertEqual(x['collisionRisk'],'unknown')

    def test_no_search_far_below(self):
        self.m['data'][280:]=1
        self.assertEqual(describe(self.s,self.m)['items'][0]['roadSupport'],'unknown')

    def test_clipped_unknown(self):
        self.s['frame']['objects'][0]['box'][3]=.999
        self.assertEqual(describe(self.s,self.m)['items'][0]['reason'],'below_region_clipped')

    def test_direct_and_side(self):
        self.m['data'][:]=1
        self.s['frame']['objects'].append(dict(classId=0,box=[.1,.3,.2,.7]))
        items=describe(self.s,self.m)['items']
        self.assertEqual([x['imagePosition'] for x in items],['center','other'])
        self.assertTrue(all(x['roadSupport']=='direct' for x in items))

    def test_expired(self):
        self.assertEqual(describe(dict(status='unknown',reason='expired'),self.m)['items'],[])


if __name__=='__main__':unittest.main()
