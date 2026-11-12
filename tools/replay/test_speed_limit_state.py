import unittest

import speed_limit_state as state

EVENTS = [{'t': 100.0, 'value': 120}, {'t': 200.0, 'value': 80}]


class SpeedLimitStateTests(unittest.TestCase):
    def test_no_event_yet(self):
        self.assertIsNone(state.current(EVENTS, 50))

    def test_holds_until_next_event(self):
        result = state.current(EVENTS, 150, ttl=300)
        self.assertEqual(result['value'], 120)
        self.assertEqual(result['age'], 50)
        self.assertFalse(result['stale'])

    def test_refreshes_at_next_event(self):
        result = state.current(EVENTS, 260, ttl=300)
        self.assertEqual(result['value'], 80)
        self.assertEqual(result['age'], 60)

    def test_old_limit_is_stale(self):
        result = state.current(EVENTS, 700, ttl=300)
        self.assertTrue(result['stale'])
        self.assertEqual(result['value'], 80)

    def test_ttl_boundary_is_not_stale(self):
        result = state.current(EVENTS, 500, ttl=300)
        self.assertFalse(result['stale'])


if __name__ == '__main__':
    unittest.main()
