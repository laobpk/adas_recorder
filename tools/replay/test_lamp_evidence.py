import unittest
from lamp_evidence import assemble

class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.case=dict(id=1,session='s',time=1,box=[0,0,.1,.1],modelLabel='red',rawScore=.99)
    def test_number_never_becomes_light_or_speed(self):
        r=assemble(self.case,dict(id=1,text=['19'],scores=[.9]))
        self.assertTrue(r['numericDisplaySuspect'])
        self.assertEqual(r['signalState'],'unknown')
        self.assertEqual(r['objectType'],'unknown')
    def test_absent_or_low_ocr_not_lamp_confirmation(self):
        for text,scores in [([],[]),(['19'],[.7]),(['red'],[.99])]:
            r=assemble(self.case,dict(id=1,text=text,scores=scores))
            self.assertFalse(r['numericDisplaySuspect'])
            self.assertEqual(r['signalState'],'unknown')
    def test_manual_label_not_used(self):
        o=dict(id=1,text=[],scores=[])
        self.assertEqual(assemble(self.case,o),assemble(dict(self.case,reviewCategory='signal_body'),o))
    def test_bad_inputs(self):
        for o in [dict(id=2,text=[],scores=[]),dict(id=1,text=['1'],scores=[]),dict(id=1,text=['1'],scores=[float('nan')])]:
            with self.assertRaises(ValueError):assemble(self.case,o)

if __name__=='__main__':unittest.main()
