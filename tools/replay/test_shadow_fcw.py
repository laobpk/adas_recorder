import unittest

import shadow_fcw as sf


def sequence(ttc, step=1.0, u0=0.05):
    frames = []
    t = 0.0
    while t < ttc * 0.7:
        u = u0 * ttc / (ttc - t)
        frames.append({'time': t,
                       'lead': {'x1': 0.45, 'y1': 0.445 + u - 0.1, 'x2': 0.55, 'y2': 0.445 + u, 'score': 0.9},
                       'ttc': None})
        t += step
    return frames


class ShadowFcwTests(unittest.TestCase):
    def test_recovers_synthetic_ttc(self):
        for ttc in (2.0, 3.0, 5.0, 10.0):
            frames = sequence(ttc, step=0.5)
            sf.compute_ttc(frames)
            values = [f['ttc'] for f in frames if f['ttc']]
            self.assertTrue(values, f'no TTC for {ttc}s')
            best = min(values, key=lambda value: abs(value - ttc))
            self.assertLess(abs(best - ttc) / ttc, 0.5, f'{ttc}s -> {best}s')

    def test_fast_closure_is_not_rejected(self):
        frames = sequence(2.0, step=0.5)
        sf.compute_ttc(frames)
        self.assertTrue(any(f['ttc'] and f['ttc'] < 3.0 for f in frames))

    def test_events_for_close_following_only(self):
        close = sequence(2.5, step=0.5)
        sf.compute_ttc(close)
        self.assertGreaterEqual(len(sf.build_events(close)), 1)
        far = sequence(10.0, step=0.5)
        sf.compute_ttc(far)
        self.assertEqual(sf.build_events(far), [])

    def test_jump_is_rejected(self):
        frames = sequence(4.0, step=0.5)
        frames[2]['lead']['y2'] = 0.445 + 0.5
        sf.compute_ttc(frames)
        self.assertIsNone(frames[2]['ttc'])


if __name__ == '__main__':
    unittest.main()
