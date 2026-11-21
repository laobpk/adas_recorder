import unittest

import speed_limit_evidence as evidence


class SpeedLimitEvidenceTests(unittest.TestCase):
    def test_120_versus_20_keeps_both_candidates(self):
        hits = [{'time': 1098.4, 'value': 20, 'width': 52},
                {'time': 1098.8, 'value': 120, 'width': 76},
                {'time': 1099.0, 'value': 120, 'width': 70}]
        result = evidence.evidence(hits, 1097, 1100)
        self.assertEqual(result['recognizedValue'], 120)
        self.assertIsNone(result['applicableLimit'])
        self.assertEqual(result['applicability'], 'unknown')
        values = [item['value'] for item in result['candidates']]
        self.assertIn(20, values)
        self.assertIn(120, values)
        twenty = next(item for item in result['candidates'] if item['value'] == 20)
        self.assertEqual(twenty['votes'], 1)
        self.assertEqual(twenty['sourceTimes'], [1098.4])

    def test_single_candidate_is_still_not_applicable(self):
        result = evidence.evidence([{'time': 10.0, 'value': 80, 'width': 40}], 9, 11)
        self.assertEqual(result['recognizedValue'], 80)
        self.assertIsNone(result['applicableLimit'])
        self.assertEqual(result['reason'], 'lane_assignment_unverified')

    def test_conflicting_equal_evidence_is_not_resolved_by_default(self):
        hits = [{'time': 20.0, 'value': 100, 'width': 50},
                {'time': 20.5, 'value': 80, 'width': 50}]
        result = evidence.evidence(hits, 19, 21)
        self.assertEqual(result['applicability'], 'unknown')
        self.assertIsNone(result['applicableLimit'])
        self.assertEqual(len(result['candidates']), 2)

    def test_empty_window(self):
        result = evidence.evidence([], 1, 2)
        self.assertIsNone(result['recognizedValue'])
        self.assertEqual(result['reason'], 'no_readings')

    def test_readings_outside_window_are_ignored(self):
        hits = [{'time': 5.0, 'value': 40, 'width': 30},
                {'time': 30.0, 'value': 60, 'width': 30}]
        self.assertEqual(evidence.evidence(hits, 0, 10)['recognizedValue'], 40)
        self.assertEqual(evidence.evidence(hits, 20, 40)['recognizedValue'], 60)


class ReplayEvidenceTests(unittest.TestCase):
    def test_simultaneous_tracks_remain_separate_and_unknown(self):
        tracks = [
            {'t': 499.729, 'end': 499.929, 'value': 40, 'widthPx': 60},
            {'t': 499.729, 'end': 499.862, 'value': 60, 'widthPx': 56},
        ]
        result = evidence.for_replay(tracks, [], 500)
        self.assertEqual({item['value'] for item in result['candidates']}, {40, 60})
        self.assertIsNone(result['applicableLimit'])
        self.assertEqual(result['source'], 'fast_scan')

    def test_future_and_expired_tracks_do_not_appear(self):
        tracks = [{'t': 10, 'end': 11, 'value': 80}]
        for time in (10.5, 14):
            self.assertEqual(evidence.for_replay(tracks, [], time)['candidates'], [])


if __name__ == '__main__':
    unittest.main()
