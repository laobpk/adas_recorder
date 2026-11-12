import copy
import unittest

from diagnose_objects import compare


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.a = {'id': 'a', 'sourceSignature': {'v': 1}, 'modelSha256': {'m': 'x'},
                  'frames': [{'time': 1., 'objects': []}]}
        self.b = copy.deepcopy(self.a)
        self.b['id'] = 'b'
        self.b['frames'][0]['objects'] = [
            {'classId': 7, 'score': .2, 'box': [.4, .4, .5, .6]},
            {'classId': 9, 'score': .2, 'box': [.4, .4, .5, .6]}]

    def test_roi_counts_frames_not_objects(self):
        result = compare(self.a, self.b, [.3, .3, .6, .7])
        self.assertEqual(result['baselineRoiHitFrames'], 0)
        self.assertEqual(result['candidateRoiHitFrames'], 1)
        self.assertEqual(len(result['rows'][0]['candidate']), 1)

    def test_reject_unaligned_or_changed_sources(self):
        for field, value in [('sourceSignature', {}), ('modelSha256', {}),
                             ('postprocess', {'version': 'v1'}), ('frames', [])]:
            b = dict(self.b, **{field: value})
            with self.assertRaises(ValueError):
                compare(self.a, b, [0, 0, 1, 1])


if __name__ == '__main__':
    unittest.main()
