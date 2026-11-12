import unittest

import shadow_ldw


def frames(values):
    return [{'time': float(index), 'distance': {'left': left, 'right': right}}
            for index, (left, right) in enumerate(values)]


class ShadowLdwTests(unittest.TestCase):
    def test_two_close_frames_make_an_event(self):
        events = shadow_ldw.build_events(frames([(40, 40), (10, 40), (10, 40), (40, 40)]))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['side'], 'left')
        self.assertEqual(events[0]['minDistancePx'], 10)

    def test_single_close_frame_is_not_an_event(self):
        events = shadow_ldw.build_events(frames([(40, 40), (10, 40), (40, 40)]))
        self.assertEqual(events, [])

    def test_inside_frames_do_not_fire(self):
        events = shadow_ldw.build_events(frames([(40, 40)] * 5))
        self.assertEqual(events, [])

    def test_sustained_crossed_is_an_event(self):
        events = shadow_ldw.build_events(frames([(40, 40), (-100, 40), (-100, 40)]))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['severity'], 'crossed')

    def test_speed_uses_past_samples_only(self):
        speeds = [(100.0, 10.0), (101.0, 12.0), (105.0, 5.0)]
        self.assertIsNone(shadow_ldw.speed_at(speeds, 99.0))
        self.assertEqual(shadow_ldw.speed_at(speeds, 100.5), 10.0)
        self.assertEqual(shadow_ldw.speed_at(speeds, 104.0), 12.0)
        self.assertIsNone(shadow_ldw.speed_at(speeds, 110.0))

    def test_missing_speed_is_gps_unavailable(self):
        result = shadow_ldw.side_state([], 'left', shadow_ldw.SIDES['left'], None)
        self.assertEqual(result['status'], 'unknown')
        self.assertEqual(result['reason'], 'gps_unavailable')

    def test_right_side_and_merging(self):
        rows = [(40, 5), (40, 5), (40, 40), (40, 5), (40, 5)]
        samples = [{'time': index * 0.5, 'distance': {'left': left, 'right': right}}
                   for index, (left, right) in enumerate(rows)]
        events = shadow_ldw.build_events(samples)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['side'], 'right')
        self.assertEqual(events[0]['frames'], 4)

    def test_missing_time_cannot_join_single_observations(self):
        samples=frames([(10,40),(10,40)])
        samples[1]['time']=10
        self.assertEqual(shadow_ldw.build_events(samples),[])

    def test_single_crossed_with_near_is_not_sustained(self):
        event=shadow_ldw.build_events(frames([(10,40),(-60,40),(10,40)]))[0]
        self.assertTrue(event['containsCrossed'])
        self.assertEqual(event['maxConsecutiveCrossed'],1)
        self.assertEqual(event['severity'],'near')

    def test_low_speed_is_unknown(self):
        result = shadow_ldw.side_state([], 'left', shadow_ldw.SIDES['left'], 1.0)
        self.assertEqual(result['status'], 'unknown')
        self.assertEqual(result['reason'], 'low_speed')

    def test_separate_events_when_gap_is_large(self):
        events = shadow_ldw.build_events(frames([(10, 40), (10, 40), (40, 40), (40, 40), (40, 40), (10, 40), (10, 40)]))
        self.assertEqual(len(events), 2)


if __name__ == '__main__':
    unittest.main()

