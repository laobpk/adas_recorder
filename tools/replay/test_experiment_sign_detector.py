import unittest
import numpy as np
from experiment_sign_detector import prepare, decode, context_bounds, restore


class DetectorTests(unittest.TestCase):
    def test_letterbox_rgb_and_padding(self):
        image=np.zeros((720,1280,3),np.uint8)
        image[:,:,0]=255
        tensor,t=prepare(image)
        self.assertEqual(tensor.shape,(1,3,640,640))
        self.assertEqual(t,(.5,0,140,1280,720))
        self.assertAlmostEqual(float(tensor[0,0,0,0]),114/255)
        self.assertEqual(float(tensor[0,0,320,320]),1)
        self.assertEqual(float(tensor[0,2,320,320]),0)

    def test_decode_mapping_nms_and_class_separation(self):
        raw=np.zeros((1,6,8400),np.float32)
        raw[0,:,0]=[320,320,100,100,.9,0]
        raw[0,:,1]=[320,320,100,100,.8,0]
        raw[0,:,2]=[320,320,100,100,0,.7]
        rows=decode(raw,(.5,0,140,1280,720),{0:'A',1:'B'})
        self.assertEqual([r['modelClass'] for r in rows],['A','B'])
        np.testing.assert_allclose(rows[0]['box'],[540/1280,260/720,740/1280,460/720])

    def test_padding_and_low_scores_ignored(self):
        raw=np.zeros((1,5,8400),np.float32)
        raw[0,:,0]=[100,20,10,10,.9]
        raw[0,:,1]=[320,320,10,10,.2]
        self.assertEqual(decode(raw,(.5,0,140,1280,720),{0:'A'}),[])

    def test_malformed_outputs_rejected(self):
        with self.assertRaises(ValueError): decode(np.zeros((1,5,20)),(1,0,0,640,640),{0:'A'})
        bad=np.zeros((1,5,8400));bad[0,0,0]=np.nan
        with self.assertRaises(ValueError): decode(bad,(1,0,0,640,640),{0:'A'})

    def test_crop_restore_and_edges(self):
        bounds=context_bounds([0,0,.01,.01],1280,720)
        self.assertEqual(bounds[:2],(0,0))
        restored=restore([0,0,1,1],bounds,1280,720)
        np.testing.assert_allclose(restored,[0,0,bounds[2]/1280,bounds[3]/720])
        self.assertEqual(context_bounds([0,0,1,1],1280,720),(0,0,1280,720))


if __name__=='__main__':unittest.main()
