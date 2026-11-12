import unittest

from experiment_bgr_support import validate_dense


class DenseInputTests(unittest.TestCase):
    def test_dense(self):
        validate_dense({'params': {'fps': 5}, 'frames': [{'time': t} for t in (0, .201, .4)]})

    def test_reject_sparse_invalid_or_unordered(self):
        for times in ((0, 2, 4), (0, 0, .2), (0, .2, float('nan')), (0, .2), (.4, .2, 0)):
            with self.subTest(times=times), self.assertRaises(ValueError):
                validate_dense({'params': {'fps': 5}, 'frames': [{'time': t} for t in times]})

    def test_invalid_fps(self):
        for fps in (0, -1, float('nan')):
            with self.subTest(fps=fps), self.assertRaises(ValueError):
                validate_dense({'params': {'fps': fps}, 'frames': []})


if __name__ == '__main__':
    unittest.main()
