import unittest

from evaluate_phone_vehicles import evaluate, phone_observation


def record(boxes, width=640, height=360):
    return {'schemaVersion': 2, 'coordinateSpace': 'camera_yuv_unrotated',
            'imageWidth': width, 'imageHeight': height,
            'vehicleBoxes': boxes}


def sample(identifier, objects, status='confirmed', target='phone'):
    return {'id': identifier, 'sessionId': 's1', 'time': 1.0, 'phoneSensorTimestampNs': 100,
            'scenario': 'day', 'status': status, 'exhaustive': status == 'confirmed',
            'reviewer': 'tester' if status == 'confirmed' else '', 'objects': objects}


def dataset(samples):
    return {'schemaVersion': 1, 'scope': 'all_visible_motor_vehicles', 'evaluationTarget': 'phone',
            'samples': samples}


class PhoneEvaluationTests(unittest.TestCase):
    def test_normalizes_pixel_boxes(self):
        boxes = phone_observation(record([[0, 0, 320, 180, .9]]))
        self.assertEqual(boxes, [{'classId': 2, 'box': [0.0, 0.0, .5, .5], 'score': .9}])

    def test_matches_and_counts_false_positive(self):
        data = dataset([
            sample('a', [{'classId': 2, 'box': [.1, .1, .3, .3]}]),
            sample('b', []),
        ])
        observations = {'s1': {100: record([[64, 36, 192, 108, .8]])}}
        # Both samples point at the same observation: a is a TP, b must be one FP.
        result = evaluate(data, observations)
        self.assertEqual(result['status'], 'evaluated')
        self.assertEqual(result['confirmedFrames'], 2)
        self.assertEqual((result['tp'], result['fp'], result['fn']), (1, 1, 0))
        self.assertAlmostEqual(result['precision'], .5)
        self.assertAlmostEqual(result['recall'], 1.0)

    def test_skips_unconfirmed(self):
        data = dataset([sample('a', [], status='pending')])
        result = evaluate(data, {})
        self.assertEqual(result['status'], 'awaiting_annotations')
        self.assertEqual(result['skippedFrames'], 1)

    def test_missing_observation_raises(self):
        data = dataset([sample('a', [])])
        with self.assertRaises(ValueError):
            evaluate(data, {'s1': {}})

    def test_rejects_pc_dataset(self):
        data = dataset([sample('a', [])])
        data['evaluationTarget'] = 'pc'
        with self.assertRaises(ValueError):
            evaluate(data, {'s1': {100: record([])}})

    def test_rejects_invalid_box(self):
        with self.assertRaises(ValueError):
            phone_observation(record([[10, 10, 5, 5, .5]]))


if __name__ == '__main__':
    unittest.main()
