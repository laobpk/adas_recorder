import json
import tempfile
import unittest
from pathlib import Path

import build_hud


def frame(colour):
    return {'lights': [{'colour': colour, 'box': [0, 0, 0.1, 0.1]}] if colour else []}


class HudTests(unittest.TestCase):
    def test_vote_drops_isolated_colour(self):
        frames = [frame('red'), frame(None), frame(None), frame('red'), frame(None)]
        build_hud.vote_lights(frames)
        self.assertEqual(frames[0]['lights'], [])
        self.assertEqual(frames[3]['lights'], [])

    def test_vote_keeps_repeated_colour(self):
        frames = [frame('red'), frame('red'), frame(None)]
        build_hud.vote_lights(frames)
        self.assertTrue(frames[0]['lights'])
        self.assertTrue(frames[1]['lights'])

    def test_speed_limits_sorted_and_bom_tolerant(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'speed-limits.json'
            path.write_text('\ufeff[{"t": 20, "value": 60}, {"t": 10, "value": 40}]', encoding='utf-8')
            events = build_hud.load_speed_limits(Path(temp))
            self.assertEqual([event['t'] for event in events], [10, 20])
            self.assertEqual(events[0]['value'], 40)

    def test_speed_limit_rejects_out_of_range(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'speed-limits.json'
            path.write_text(json.dumps([{'t': 10, 'value': 300}]), encoding='utf-8')
            with self.assertRaises(ValueError):
                build_hud.load_speed_limits(Path(temp))

    def test_sustained_crossed_requires_two_frames(self):
        frames = [
            {'ldw': {'left': {'status': 'crossed'}, 'right': {'status': 'clear'}}},
            {'ldw': {'left': {'status': 'crossed'}, 'right': {'status': 'clear'}}},
            {'ldw': {'left': {'status': 'near'}, 'right': {'status': 'clear'}}},
        ]
        build_hud.mark_sustained(frames)
        self.assertFalse(frames[0]['ldw']['left']['crossedSustained'])
        self.assertTrue(frames[1]['ldw']['left']['crossedSustained'])
        self.assertFalse(frames[2]['ldw']['left']['crossedSustained'])

    def test_sustained_ignores_missing_ldw(self):
        frames = [{'ldw': {}}, {'ldw': {'left': {'status': 'crossed'}}}]
        build_hud.mark_sustained(frames)
        self.assertFalse(frames[1]['ldw']['left']['crossedSustained'])


if __name__ == '__main__':
    unittest.main()
