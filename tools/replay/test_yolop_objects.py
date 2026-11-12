import unittest
import numpy as np
from experiment_yolop_objects import decode


class DecodeTests(unittest.TestCase):
    def test_padding_scale_and_score(self):
        raw=np.array([[320,320,128,72,.8,.5]],dtype=np.float32)
        before=raw.copy();objects=decode(raw,(1280,720),(.5,0,140,640,360),.35)
        self.assertEqual(objects[0]['box'],[.4,.4,.6,.6])
        self.assertEqual(objects[0]['score'],.4)
        self.assertEqual(objects[0]['modelClassId'],0)
        np.testing.assert_array_equal(raw,before)

    def test_score_product_filters(self):
        self.assertEqual(decode(np.array([[320,320,128,72,.8,.1]],dtype=np.float32),(640,640),(1,0,0,640,640),.35),[])

    def test_nms(self):
        raw=np.array([[320,320,128,72,.8,.9],[320,320,128,72,.7,.9]],dtype=np.float32)
        self.assertEqual(len(decode(raw,(640,640),(1,0,0,640,640),.35)),1)

    def test_invalid(self):
        for raw in (np.zeros((2,85)),np.full((2,6),np.nan)):
            with self.assertRaises(ValueError):decode(raw,(640,640),(1,0,0,640,640),.35)


if __name__=='__main__':unittest.main()
