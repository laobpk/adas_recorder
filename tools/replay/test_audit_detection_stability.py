import copy
import unittest

from audit_detection_stability import audit, match


def vehicle():
    return {'classId': 2, 'score': .8, 'box': [.4, .4, .5, .6]}


def run(rows):
    return {'status': 'complete', 'frames': [{'time': i*.2, 'objects': row} for i, row in enumerate(rows)]}


class StabilityTests(unittest.TestCase):
    def test_stable_and_immutable(self):
        value = run([[vehicle()]]*3)
        original = copy.deepcopy(value)
        self.assertEqual(audit(value)['events'], [])
        self.assertEqual(value, original)

    def test_isolated(self):
        self.assertEqual(audit(run([[], [vehicle()], []]))['isolatedBoxes'], 1)

    def test_missing(self):
        self.assertEqual(audit(run([[vehicle()], [], [vehicle()]]))['possibleOneSampleGaps'], 1)

    def test_no_long_gap(self):
        value = run([[vehicle()], [], [vehicle()]])
        value['frames'][2]['time'] = 2
        self.assertEqual(audit(value)['eligibleInteriorFrames'], 0)

    def test_one_to_one(self):
        self.assertEqual(len(match([vehicle(), vehicle()], [vehicle()])), 1)

    def test_non_vehicle(self):
        obj = vehicle()
        obj['classId'] = 0
        self.assertEqual(audit(run([[], [obj], []]))['events'], [])

    def test_invalid(self):
        value = run([[], []])
        value['frames'][1]['time'] = 0
        with self.assertRaises(ValueError):
            audit(value)

    def test_boundaries(self):
        self.assertEqual(audit(run([[vehicle()], []]))['events'], [])


if __name__ == '__main__':
    unittest.main()
