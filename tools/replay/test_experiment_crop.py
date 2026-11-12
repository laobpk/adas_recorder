import unittest

from experiment_crop import crop_bounds, remap


class CropTests(unittest.TestCase):
    def test_pixel_bounds(self):
        self.assertEqual(crop_bounds([.25, .3, .75, .8], 1280, 720), (320, 216, 960, 576))

    def test_remap_without_mutating(self):
        objects = [{'box': [0, 0, 1, 1], 'score': .5}]
        result = remap(objects, (320, 216, 960, 576), 1280, 720)
        self.assertEqual(result[0]['box'], [.25, .3, .75, .8])
        self.assertEqual(objects[0]['box'], [0, 0, 1, 1])

    def test_invalid_crop(self):
        for roi in ([0, 0, 0, 1], [-1, 0, 1, 1], [0, 0, float('nan'), 1], [0, 0, .0001, .0001]):
            with self.assertRaises(ValueError):
                crop_bounds(roi, 1280, 720)


if __name__ == '__main__':
    unittest.main()
