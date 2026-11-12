import unittest
from evaluate_vehicles import evaluate, score_frame


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.obj = {'classId': 2, 'score': .9, 'box': [.1, .1, .3, .3]}
        self.sample = {'id': 's', 'sessionId': 'v', 'time': 1., 'status': 'confirmed',
                       'exhaustive': True, 'reviewer': 'test', 'objects': [self.obj],
                       'sourceSignature': {}, 'imageSize': [100, 100]}
        self.data = {'schemaVersion': 1, 'scope': 'all_visible_motor_vehicles', 'samples': [self.sample]}
        self.run = {'sourceSignature': {}, 'imageSize': [100, 100],
                    'frames': [{'time': 1., 'objects': [self.obj]}]}

    def test_duplicate_is_false_positive(self):
        self.assertEqual(score_frame([self.obj], [self.obj, self.obj]), {'tp': 1, 'fp': 1, 'fn': 0})

    def test_pending_is_not_negative(self):
        self.sample['status'] = 'pending'
        result = evaluate(self.data, {})
        self.assertEqual(result['status'], 'awaiting_annotations')
        self.assertIsNone(result['recall'])

    def test_confirmed_match(self):
        self.assertEqual(evaluate(self.data, {'v': self.run})['recall'], 1)

    def test_missing_prediction_is_error(self):
        self.run['frames'][0]['time'] = 1.1
        with self.assertRaises(ValueError):
            evaluate(self.data, {'v': self.run})

    def test_partial_annotations_rejected(self):
        self.sample['exhaustive'] = False
        with self.assertRaises(ValueError):
            evaluate(self.data, {'v': self.run})

    def test_empty_confirmed_frame_counts_false_positive(self):
        self.sample['objects'] = []
        result = evaluate(self.data, {'v': self.run})
        self.assertEqual(result['fp'], 1)
        self.assertIsNone(result['recall'])


if __name__ == '__main__':
    unittest.main()
