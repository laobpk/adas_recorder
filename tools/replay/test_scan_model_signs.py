import unittest
from scan_model_signs import times


class SamplingTests(unittest.TestCase):
    def test_sampling_includes_empty_start_without_candidate_input(self):
        self.assertEqual(times(91,30),[0,30,60,90])

    def test_invalid_interval(self):
        for duration,step in ((0,30),(90,0),(90,float('nan')),(float('inf'),30)):
            with self.assertRaises(ValueError):times(duration,step)


if __name__=='__main__':unittest.main()
