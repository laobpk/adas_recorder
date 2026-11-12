import copy
import unittest
from experiment_temporal_support import supported_candidate


class SupportTests(unittest.TestCase):
    def run_data(self):
        obj = {'classId': 2, 'score': .5, 'box': [.1,.1,.2,.2], 'detectionSource': 'crop'}
        return {'id': 'original', 'status': 'complete', 'experiment': {'kind': 'full_plus_crop'},
                'frames': [{'time': t, 'objects': [copy.deepcopy(obj)]} for t in (0,.2,.4)]}

    def test_past_only_and_no_synthetic_boxes(self):
        run = self.run_data()
        saved = copy.deepcopy(run)
        run['frames'][2]['objects'] = []
        result = supported_candidate(run)
        self.assertEqual(len(result['frames'][0]['objects']), 0)
        self.assertEqual(len(result['frames'][1]['objects']), 1)
        self.assertEqual(result['frames'][2]['objects'], [])
        self.assertEqual(run['frames'][:2], saved['frames'][:2])
        self.assertEqual(result['frames'][1]['objects'][0]['pastSupport'][0]['time'], 0)

    def test_gap_and_unrelated_neighbor(self):
        run = self.run_data()
        run['frames'][1]['objects'][0]['box'] = [.7,.7,.8,.8]
        run['frames'][2]['time'] = 2
        self.assertTrue(all(not f['objects'] for f in supported_candidate(run)['frames']))

    def test_high_score_and_full_frame_survive(self):
        run = self.run_data()
        run['frames'][0]['objects'][0]['score'] = .7
        del run['frames'][1]['objects'][0]['detectionSource']
        result = supported_candidate(run)
        self.assertEqual(len(result['frames'][0]['objects']), 1)
        self.assertEqual(run['frames'][1]['objects'], result['frames'][1]['objects'])

    def test_chronology_required(self):
        run = self.run_data()
        run['frames'][1]['time'] = 0
        with self.assertRaises(ValueError):
            supported_candidate(run)

    def test_weak_history_supports_current_detection_only(self):
        run = self.run_data()
        run['frames'][0]['objects'][0]['score'] = .4
        run['frames'][1]['time'] = .4
        run['frames'][2]['time'] = .6
        run['frames'][2]['objects'] = []
        self.assertEqual(supported_candidate(run)['frames'][1]['objects'], [])
        result = supported_candidate(run, previous_score=.35)
        self.assertEqual(len(result['frames'][1]['objects']), 1)
        self.assertEqual(result['frames'][2]['objects'], [])


if __name__ == '__main__':
    unittest.main()
