import unittest

import cv2
import numpy as np

from lamp_motion import follow, motion


class MotionTests(unittest.TestCase):
    def frames(self):
        center=np.zeros((100,160,3),dtype=np.uint8)
        center[45:53,45:53,0]=220;center[45:53,100:108,0]=220
        shift=lambda dx:cv2.warpAffine(center,np.float32([[1,0,dx],[0,1,0]]),(160,100))
        return shift(-2),center,shift(2)

    def test_translation(self):
        frames=self.frames();original=frames[1].copy()
        result=motion(*frames,[.2,.3,.8,.7],[0,.2,.4])
        self.assertTrue(result['motionPair'])
        np.testing.assert_array_equal(frames[1],original)

    def test_disappearance(self):
        a,b,c=self.frames();c[:]=0
        self.assertFalse(motion(a,b,c,[.2,.3,.8,.7],[0,.2,.4])['motionPair'])

    def test_empty(self):
        a=np.zeros((100,160,3),dtype=np.uint8)
        self.assertFalse(motion(a,a,a,[0,0,1,1],[0,.2,.4])['motionPair'])
        self.assertEqual(follow(a[:,:,0],a[:,:,0],[]),[])

    def test_stationary_is_not_vehicle_proof(self):
        _,a,_=self.frames()
        self.assertTrue(motion(a,a,a,[0,0,1,1],[0,.2,.4])['motionPair'])

    def test_gap_or_time_invalid(self):
        for times in ([0,.2,2],[0,0,.2],[0,.2,float('nan')]):
            with self.subTest(times=times),self.assertRaises(ValueError):motion(*self.frames(),[0,0,1,1],times)

    def test_shape(self):
        a,b,c=self.frames()
        with self.assertRaises(ValueError):motion(a,b,c[:50],[0,0,1,1],[0,.2,.4])


if __name__=='__main__':unittest.main()
