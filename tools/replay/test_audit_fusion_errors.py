import copy
import unittest

from audit_fusion_errors import classify, filter_supplemental


class AuditTests(unittest.TestCase):
    def test_duplicate_and_localization(self):
        truth = [{'box': [.1, .1, .3, .3]}]
        predictions = [
            {'box': [.1, .1, .3, .3], 'score': .9},
            {'box': [.1, .1, .3, .3], 'score': .8},
            {'box': [.2, .1, .4, .3], 'score': .7},
            {'box': [.8, .8, .9, .9], 'score': .6}]
        self.assertEqual([o['category'] for o in classify(truth, predictions)],
                         ['matched', 'duplicate', 'localization_or_nearby', 'unmatched_low_overlap'])

    def test_original_predictions_preserved_and_input_immutable(self):
        base = {'score': .1, 'box': [.1, .1, .3, .3]}
        run = {'id': 'original', 'experiment': {'kind': 'full_plus_crop'}, 'frames': [{'objects': [base,
            dict(base, detectionSource='crop', score=.5), dict(base, detectionSource='crop', score=.8)]}]}
        original = copy.deepcopy(run)
        result = filter_supplemental(run, .8)
        self.assertEqual(result['frames'][0]['objects'], [base, dict(base, detectionSource='crop', score=.8)])
        self.assertEqual(run, original)
        self.assertEqual(result['objectCount'], 2)
        self.assertEqual(result['fusionCounts']['low_confidence'], 1)
        self.assertNotEqual(result['id'], run['id'])
        self.assertEqual(result['experiment']['derivedFromFusionRunId'], run['id'])


if __name__ == '__main__':
    unittest.main()
