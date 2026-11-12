import unittest
import cv2
import numpy as np
from sign_shape_evidence import appearance


class AppearanceTests(unittest.TestCase):
    def test_ring_is_not_speed_limit(self):
        im = np.full((60,60,3), 210, np.uint8)
        cv2.circle(im,(30,30),23,(220,0,0),5)
        r = appearance(im)
        self.assertEqual(r['typeCue'], 'red_ring_white_center')
        self.assertEqual(r['objectType'], 'unknown')
        self.assertIsNone(r['effectiveSpeedLimitKmh'])

    def test_colored_lamps_not_classified(self):
        for color in ((255,0,0),(0,255,0),(255,255,0)):
            im = np.zeros((60,60,3), np.uint8)
            cv2.circle(im,(30,30),23,color,-1)
            r = appearance(im)
            self.assertEqual(r['typeCue'], 'unknown')
            self.assertEqual(r['objectType'], 'unknown')

    def test_partial_red_arc_not_ring(self):
        im = np.full((60,60,3),210,np.uint8)
        cv2.ellipse(im,(30,30),(23,23),0,0,100,(220,0,0),5)
        self.assertEqual(appearance(im)['typeCue'], 'unknown')

    def test_small_invalid_and_unchanged(self):
        im = np.zeros((5,5,3),np.uint8)
        self.assertEqual(appearance(im)['reason'],'too_small')
        self.assertFalse(im.any())
        for bad in (np.zeros((0,0,3),np.uint8), np.zeros((20,20)), np.zeros((20,20,3))):
            with self.assertRaises(ValueError): appearance(bad)


if __name__ == '__main__': unittest.main()
