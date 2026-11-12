import unittest

from download_yolox_m import SIZE, validate_range


class DownloadTests(unittest.TestCase):
    def test_exact_range(self):
        validate_range(206,f'bytes 0-1023/{SIZE}',0,1023)

    def test_ignored_range(self):
        with self.assertRaises(ValueError):validate_range(200,None,0,1023)

    def test_wrong_range_or_size(self):
        for header in (f'bytes 1-1024/{SIZE}',f'bytes 0-1023/{SIZE+1}',None):
            with self.subTest(header=header),self.assertRaises(ValueError):validate_range(206,header,0,1023)


if __name__=='__main__':unittest.main()
