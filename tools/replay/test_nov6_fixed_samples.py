import json
import unittest
from pathlib import Path

FIXTURE = Path('../../reports/20261106_commute/fixed-samples')
LABELS = {'cones_visible', 'false_positive_traffic_light'}
GROUPS = {'red_light': 3, 'left_construction': 3, 'right_construction': 2}


class FixedSampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((FIXTURE / 'labels.json').read_text(encoding='utf-8'))
        cls.samples = cls.data['samples']

    def test_counts_and_ids(self):
        self.assertEqual(self.data['session'], '20261106_073531')
        self.assertEqual(len(self.samples), 8)
        ids = [sample['id'] for sample in self.samples]
        self.assertEqual(len(ids), len(set(ids)))
        counts = {}
        for sample in self.samples:
            counts[sample['group']] = counts.get(sample['group'], 0) + 1
        self.assertEqual(counts, GROUPS)

    def test_boxes_are_normalized_and_ordered(self):
        for sample in self.samples:
            self.assertTrue(sample['boxes'], sample['id'])
            for box in sample['boxes']:
                self.assertLess(box['x1'], box['x2'], sample['id'])
                self.assertLess(box['y1'], box['y2'], sample['id'])
                for key in ('x1', 'y1', 'x2', 'y2'):
                    self.assertGreaterEqual(box[key], 0, sample['id'])
                    self.assertLessEqual(box[key], 1, sample['id'])
                self.assertGreater(box['score'], 0, sample['id'])
                self.assertLessEqual(box['score'], 1, sample['id'])

    def test_labels_and_alignment(self):
        for sample in self.samples:
            self.assertIn(sample['label'], LABELS, sample['id'])
            self.assertLess(sample['ptsErrorMs'], 5, sample['id'])
            self.assertEqual(len(sample['rgbSha256']), 64, sample['id'])
            self.assertIn(sample['laneRelation'], {'none', 'left_local', 'right_local'})

    def test_images_exist(self):
        for sample in self.samples:
            for suffix in ('raw', 'overlay'):
                path = FIXTURE / f'{sample["id"]}-{suffix}.png'
                self.assertTrue(path.is_file(), str(path))
                self.assertGreater(path.stat().st_size, 10_000, str(path))


if __name__ == '__main__':
    unittest.main()
