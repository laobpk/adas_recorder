import unittest
import numpy as np
from road_context import contact, polygons


class RoadContextTests(unittest.TestCase):
    def test_full_and_empty(self):
        self.assertEqual(contact(np.ones((20,40),dtype=np.uint8),[.2,.2,.8,.8])['maskFraction'],1)
        self.assertEqual(contact(np.zeros((20,40),dtype=np.uint8),[.2,.2,.8,.8])['maskFraction'],0)

    def test_clipped_small_box(self):
        r=contact(np.ones((20,40),dtype=np.uint8),[.999,.999,1,1])
        self.assertTrue(r['bottomClipped']);self.assertGreater(r['samplePixels'],0)

    def test_holes(self):
        mask=np.zeros((30,30),dtype=np.uint8);mask[2:28,2:28]=1;mask[10:20,10:20]=0
        self.assertEqual(len(polygons(mask)),2)

    def test_invalid(self):
        for mask in (np.empty((0,1)),np.full((2,2),2)):
            with self.assertRaises(ValueError):contact(mask,[0,0,1,1])
        with self.assertRaises(ValueError):contact(np.zeros((2,2)),[0,0,0,1])

    def test_input_unchanged(self):
        mask=np.ones((20,40),dtype=np.uint8);original=mask.copy()
        contact(mask,[0,0,1,1]);polygons(mask)
        np.testing.assert_array_equal(mask,original)


if __name__=='__main__':unittest.main()
