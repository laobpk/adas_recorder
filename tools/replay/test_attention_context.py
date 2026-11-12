import copy
import unittest
import numpy as np
from attention_context import describe


class AttentionTests(unittest.TestCase):
    def setUp(self):
        self.selection=dict(status='observed',sourceTime=1,frame=dict(objects=[
            dict(classId=2,box=[.4,.3,.6,.7]),dict(classId=0,box=[.05,.3,.15,.7])]))
        self.mask=dict(time=1,data=np.ones((360,640),np.uint8))

    def test_center_and_side_retained(self):
        original=copy.deepcopy(self.selection)
        result=describe(self.selection,self.mask)
        self.assertEqual([x['status'] for x in result['items']],['center_road_candidate','other_road_candidate'])
        self.assertEqual(self.selection,original)

    def test_empty_road_unknown(self):
        self.mask['data'][:]=0
        self.assertTrue(all(x['status']=='unknown' for x in describe(self.selection,self.mask)['items']))

    def test_mask_alignment(self):
        self.mask['time']=1.01
        self.assertEqual(describe(self.selection,self.mask)['status'],'unknown')
        self.assertEqual(len(describe(self.selection,None)['items']),2)

    def test_clipped_unknown(self):
        self.selection['frame']['objects'][0]['box'][3]=1
        self.assertEqual(describe(self.selection,self.mask)['items'][0]['reason'],'bottom_clipped')

    def test_expired_no_old_items(self):
        self.assertEqual(describe(dict(status='unknown',reason='expired'),self.mask)['items'],[])

    def test_other_classes_not_removed(self):
        self.selection['frame']['objects'][0]['classId']=9
        self.assertEqual(describe(self.selection,self.mask)['items'][0]['reason'],'unsupported_class')


if __name__=='__main__':unittest.main()
