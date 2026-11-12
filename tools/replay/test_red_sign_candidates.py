import unittest
import cv2
import numpy as np
from red_sign_candidates import proposals
from export_sign_window import sample_times


class ProposalTests(unittest.TestCase):
    def test_expanded_region_and_invalid_region(self):
        image=np.zeros((720,1280,3),np.uint8)
        cv2.circle(image,(100,350),25,(255,0,0),4)
        self.assertEqual(len(proposals(image,(0,.1,1,.7))),1)
        with self.assertRaises(ValueError):proposals(image,(.8,0,.2,1))

    def test_red_circle_is_candidate_not_semantics(self):
        image=np.zeros((720,1280,3),np.uint8)
        cv2.circle(image,(1000,350),25,(255,0,0),4)
        boxes=proposals(image)
        self.assertEqual(len(boxes),1)
        self.assertTrue(boxes[0][0]<1000/1280<boxes[0][2])

    def test_empty_and_small(self):
        image=np.zeros((720,1280,3),np.uint8);image[350,1000]=[255,0,0]
        self.assertEqual(proposals(image),[])

    def test_fixed_region_scope(self):
        image=np.zeros((720,1280,3),np.uint8)
        cv2.circle(image,(100,350),25,(255,0,0),4)
        self.assertEqual(proposals(image),[])

    def test_bounded_sampling(self):
        self.assertEqual(len(sample_times(1817,2,4)),9)
        with self.assertRaises(ValueError):sample_times(0,100,4)


if __name__=='__main__':unittest.main()
