import unittest

from lane_calibration import calibrate_frame


def synthetic(height=1.1, offset=0.2, principal_x=0.41, horizon=0.45,
              lane_width=3.5, image=(720, 1280)):
    """Project the two lane boundaries for a flat road with a known camera pose."""
    height_px, width_px = image
    factor = height_px / width_px

    def x_of(lateral, y):
        return principal_x + (lateral / height) * factor * (y - horizon)

    left = [(x_of(-lane_width / 2 - offset, 0.62), 0.62), (x_of(-lane_width / 2 - offset, 0.80), 0.80)]
    right = [(x_of(lane_width / 2 - offset, 0.62), 0.62), (x_of(lane_width / 2 - offset, 0.80), 0.80)]
    return left, right


def line_of(points):
    (x1, y1), (x2, y2) = points
    slope = (x2 - x1) / (y2 - y1)
    return {'slope': slope, 'intercept': x1 - slope * y1}


class CalibrationTests(unittest.TestCase):
    def test_recovers_known_geometry(self):
        left, right = synthetic()
        result = calibrate_frame(line_of(left), line_of(right), 3.5)
        self.assertAlmostEqual(result['cameraHeightM'], 1.1, places=2)
        self.assertAlmostEqual(result['cameraOffsetM'], 0.2, places=2)
        self.assertAlmostEqual(result['vanishingPointX'], 0.41, places=2)
        self.assertIsNone(result['principalX'])
        self.assertFalse(result['metricValidated'])
        self.assertAlmostEqual(result['horizon'], 0.45, places=2)

    def test_k_matches_lane_width_over_height(self):
        left, right = synthetic(height=1.2, lane_width=3.75)
        result = calibrate_frame(line_of(left), line_of(right), 3.75)
        expected = (3.75 / 1.2) * (720 / 1280)
        self.assertAlmostEqual(result['k'], expected, places=3)

    def test_rejects_nonfinite_and_invalid_scale(self):
        left,right=synthetic()
        for width in (0,-1,float('nan'),float('inf'),True):
            with self.subTest(width=width),self.assertRaises(ValueError):
                calibrate_frame(line_of(left),line_of(right),width)

    def test_assumed_width_changes_metric_not_pixel_geometry(self):
        left,right=synthetic()
        a=calibrate_frame(line_of(left),line_of(right),3.5)
        b=calibrate_frame(line_of(left),line_of(right),7)
        self.assertEqual(a['k'],b['k'])
        self.assertEqual(a['vanishingPointX'],b['vanishingPointX'])
        self.assertAlmostEqual(b['cameraHeightM'],a['cameraHeightM']*2,places=2)
        self.assertFalse(b['metricValidated'])

    def test_rejects_collapsed_width(self):
        left = [(0.4, 0.62), (0.3, 0.80)]
        right = [(0.5, 0.62), (0.4, 0.80)]
        with self.assertRaises(ValueError):
            calibrate_frame(line_of(left), line_of(right), 3.5)


if __name__ == '__main__':
    unittest.main()
