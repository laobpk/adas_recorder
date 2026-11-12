import copy
import unittest

from experiment_fusion import fuse


class FusionTests(unittest.TestCase):
    def setUp(self):
        self.full = {'id': 'a', 'status': 'complete', 'params': {}, 'imageSize': [100, 100],
                     'sourceSignature': {}, 'modelSha256': {}, 'frames': [{'time': 1,
                     'objects': [{'classId': 2, 'score': .8, 'box': [.7, .4, .9, .7]}]}]}
        self.crop = copy.deepcopy(self.full)
        self.crop.update(id='b', parentRunId='a', experiment={'kind': 'crop_only',
                         'pixelBounds': [25, 25, 75, 75], 'roi': [.25, .25, .75, .75]})

    def test_add_and_preserve(self):
        self.crop['frames'][0]['objects'] = [{'classId': 7, 'score': .7, 'box': [.4, .4, .6, .6]}]
        saved = copy.deepcopy(self.full)
        r = fuse(self.full, self.crop)
        self.assertEqual(r['frames'][0]['objects'][:1], saved['frames'][0]['objects'])
        self.assertEqual(r['fusionCounts']['added'], 1)
        self.assertEqual(self.full, saved)

    def test_edge_and_non_vehicle(self):
        self.crop['frames'][0]['objects'] = [
            {'classId': 7, 'score': .7, 'box': [.4, .4, .75, .6]},
            {'classId': 9, 'score': .7, 'box': [.4, .4, .6, .6]}]
        r = fuse(self.full, self.crop)
        self.assertEqual(r['fusionCounts'], {'added': 0, 'edge': 1, 'duplicate': 0, 'non_vehicle': 1})

    def test_cross_class_duplicate(self):
        self.full['frames'][0]['objects'][0]['box'] = [.4, .4, .6, .6]
        self.crop['frames'][0]['objects'] = [{'classId': 7, 'score': .9, 'box': [.4, .4, .6, .6]}]
        self.assertEqual(fuse(self.full, self.crop)['fusionCounts']['duplicate'], 1)

    def test_reject_mismatched_parent_and_time(self):
        for key, value in [('parentRunId', 'wrong'), ('frames', [{'time': 2, 'objects': []}])]:
            candidate = dict(self.crop, **{key: value})
            with self.assertRaises(ValueError):
                fuse(self.full, candidate)


if __name__ == '__main__':
    unittest.main()
