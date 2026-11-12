import unittest
from sign_ocr_baseline import text_evidence,inset_bounds,extend_bottom


class TextTests(unittest.TestCase):
    def test_extension_and_clipping(self):
        self.assertEqual(extend_bottom((10,20,50,60),1,90),(10,20,50,90))
        self.assertEqual(extend_bottom((10,20,50,60),0,90),(10,20,50,60))
        with self.assertRaises(ValueError):extend_bottom((10,20,50,60),-1,90)

    def test_inset_geometry_and_default(self):
        self.assertEqual(inset_bounds((10,20,110,70),.2),(30,30,90,60))
        self.assertEqual(inset_bounds((10,20,110,70),0),(10,20,110,70))

    def test_invalid_inset(self):
        for value in (-.1,.4,float('nan')):
            with self.assertRaises(ValueError):inset_bounds((0,0,100,100),value)
        with self.assertRaises(ValueError):inset_bounds((0,0,1,1),.2)

    def test_digits_not_speed(self):
        r=text_evidence('100',.99)
        self.assertEqual(r['integerReading'],100)
        self.assertIsNone(r['speedLimitKmh'])
        self.assertEqual(r['signType'],'unknown')

    def test_no_unit_or_letter_guess(self):
        for text in ('40t','4.5m','1O0','120 km/h','限速80','80/60','-40','1000',''):
            self.assertIsNone(text_evidence(text,.9)['integerReading'])

    def test_whitespace(self):
        self.assertEqual(text_evidence(' 80 ',.8)['integerReading'],80)

    def test_invalid_score(self):
        for score in (float('nan'),-1,1.2):
            with self.assertRaises(ValueError):text_evidence('100',score)


if __name__=='__main__':unittest.main()
