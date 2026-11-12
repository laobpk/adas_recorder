import json
import tempfile
import unittest
from pathlib import Path

import session_calibration as sc


def make_session(root, name='20260101_000000'):
    folder = Path(root) / name
    folder.mkdir(parents=True)
    (folder / 'camera.mp4').write_bytes(b'')
    return name


class SessionCalibrationTests(unittest.TestCase):
    def test_writes_left_line_from_two_points(self):
        with tempfile.TemporaryDirectory() as root:
            name = make_session(root)
            original = sc.CALIB_DIR
            sc.CALIB_DIR = Path(root) / 'calibration' / 'sessions'
            try:
                result = sc.save(root, name, {'time': 12.5, 'points': [[0.30, 0.80], [0.40, 0.60]]})
                self.assertTrue(Path(result['written']).is_file())
                data = json.loads(Path(result['written']).read_text(encoding='utf-8'))
                self.assertAlmostEqual(data['left']['slope'], -0.5, places=6)
                self.assertEqual(data['left']['sourceSeconds'], 12.5)
                self.assertEqual(data['right']['slope'], sc.DEFAULT['right']['slope'])
            finally:
                sc.CALIB_DIR = original

    def test_snap_moves_click_to_run_centre(self):
        rows = [{'y': 0.60, 'runs': [[0.30, 0.34]]}, {'y': 0.78, 'runs': []}]
        snapped, info = sc._snap([[0.325, 0.60], [0.62, 0.78]], rows)
        self.assertAlmostEqual(snapped[0][0], 0.32, places=6)
        self.assertEqual(snapped[1], [0.62, 0.78])
        self.assertGreater(info[0]['runWidth'], 0)
        self.assertIsNone(info[1]['runWidth'])

    def test_right_side_keeps_left(self):
        with tempfile.TemporaryDirectory() as root:
            name = make_session(root)
            original = sc.CALIB_DIR
            sc.CALIB_DIR = Path(root) / 'calibration' / 'sessions'
            try:
                sc.save(root, name, {'time': 1.0, 'side': 'left', 'points': [[0.30, 0.80], [0.40, 0.60]]})
                result = sc.save(root, name, {'time': 2.0, 'side': 'right', 'points': [[0.60, 0.60], [0.70, 0.80]]})
                data = json.loads(Path(result['written']).read_text(encoding='utf-8'))
                self.assertAlmostEqual(data['right']['slope'], 0.5, places=6)
                self.assertAlmostEqual(data['left']['slope'], -0.5, places=6)
                self.assertEqual(data['right']['sourceSeconds'], 2.0)
            finally:
                sc.CALIB_DIR = original

    def test_rejects_positive_slope(self):
        with tempfile.TemporaryDirectory() as root:
            name = make_session(root)
            with self.assertRaises(ValueError):
                sc.save(root, name, {'time': 1.0, 'points': [[0.30, 0.60], [0.40, 0.80]]})

    def test_rejects_out_of_range_point(self):
        with tempfile.TemporaryDirectory() as root:
            name = make_session(root)
            with self.assertRaises(ValueError):
                sc.save(root, name, {'time': 1.0, 'points': [[1.2, 0.6], [0.3, 0.8]]})

    def test_rejects_missing_points(self):
        with tempfile.TemporaryDirectory() as root:
            name = make_session(root)
            with self.assertRaises(ValueError):
                sc.save(root, name, {'time': 1.0, 'points': [[0.3, 0.6]]})

    def test_unknown_session_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                sc.save(root, 'nope', {'time': 1.0, 'points': [[0.3, 0.8], [0.4, 0.6]]})


if __name__ == '__main__':
    unittest.main()
