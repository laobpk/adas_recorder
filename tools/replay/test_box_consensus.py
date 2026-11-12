import copy
import unittest
from experiment_box_consensus import consensus


class ConsensusTests(unittest.TestCase):
    def test_one_to_one_and_input_unchanged(self):
        obj = {'classId': 2, 'score': .8, 'box': [.1,.1,.3,.3]}
        crop = dict(obj, box=[.12,.12,.32,.32], exclusionReason='duplicate')
        run = {'id': 'a', 'experiment': {'kind': 'full_plus_crop'},
               'frames': [{'objects': [copy.deepcopy(obj), copy.deepcopy(obj)], 'excludedCropObjects': [crop]}]}
        original = copy.deepcopy(run)
        result = consensus(run)
        self.assertEqual(result['boxConsensusCount'], 1)
        self.assertEqual(len(result['frames'][0]['objects']), 2)
        self.assertEqual(run, original)
        changed = next(o for o in result['frames'][0]['objects'] if 'boxConsensusEvidence' in o)
        self.assertAlmostEqual(changed['box'][0], .11)

    def test_no_pair_no_change(self):
        run = {'id': 'a', 'experiment': {'kind': 'full_plus_crop'}, 'frames': [{'objects': []}]}
        self.assertEqual(consensus(run)['boxConsensusCount'], 0)
        with self.assertRaises(ValueError):
            consensus(run, float('nan'))


if __name__ == '__main__':
    unittest.main()
