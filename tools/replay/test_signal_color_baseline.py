import unittest
import numpy as np
from signal_color_baseline import color_evidence


class ColorTests(unittest.TestCase):
    def test_primary_colors(self):
        for rgb,name in [((255,0,0),'red'),((255,255,0),'yellow'),((0,255,0),'green')]:
            self.assertEqual(color_evidence(np.full((20,20,3),rgb,dtype=np.uint8))['colorCue'],name)

    def test_dark_and_white_unknown(self):
        for value in (0,80,255):
            self.assertEqual(color_evidence(np.full((20,20,3),value,dtype=np.uint8))['colorCue'],'unknown')

    def test_mixed_colors_abstain(self):
        rgb=np.zeros((20,20,3),np.uint8);rgb[:10]=[255,0,0];rgb[10:]=[0,255,0]
        self.assertEqual(color_evidence(rgb)['reason'],'mixed_colors')

    def test_red_sign_is_not_red_signal(self):
        result=color_evidence(np.full((20,20,3),(255,0,0),dtype=np.uint8))
        self.assertEqual(result['colorCue'],'red')
        self.assertEqual(result['signalState'],'unknown')
        self.assertEqual(result['trafficLightType'],'unverified')
        self.assertIsNone(result['speedLimitKmh'])

    def test_tiny_speck_abstain(self):
        rgb=np.zeros((20,20,3),np.uint8);rgb[0,0]=[0,255,0]
        self.assertEqual(color_evidence(rgb)['colorCue'],'unknown')

    def test_input_unchanged(self):
        rgb=np.zeros((20,20,3),np.uint8);before=rgb.copy();color_evidence(rgb)
        np.testing.assert_array_equal(rgb,before)

    def test_invalid_image(self):
        for rgb in (np.zeros((0,0,3),np.uint8),np.zeros((10,10),np.uint8),np.zeros((10,10,3),float)):
            with self.assertRaises(ValueError):color_evidence(rgb)


if __name__=='__main__':unittest.main()
