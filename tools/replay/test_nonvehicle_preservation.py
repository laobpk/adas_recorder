import copy
import unittest
from combine_vehicle_detectors import combine
from audit_nonvehicle_preservation import audit
from test_combine_vehicle_detectors import inputs


class PreservationTests(unittest.TestCase):
    def test_exact_and_input_unchanged(self):
        v,g=inputs();h=combine(v,g);before=copy.deepcopy((g,h))
        self.assertTrue(audit(g,h)['exactlyPreserved'])
        self.assertEqual(audit(g,h)['nonvehicleObservations'],5)
        self.assertEqual((g,h),before)

    def test_dropped_person_is_detected(self):
        v,g=inputs();h=combine(v,g)
        h['frames'][0]['objects']=[o for o in h['frames'][0]['objects'] if o['classId']!=0]
        self.assertEqual(audit(g,h)['differentFrames'],[0])

    def test_changed_score_is_detected(self):
        v,g=inputs();h=combine(v,g);h['frames'][0]['objects'][1]['score']=.1
        self.assertFalse(audit(g,h)['exactlyPreserved'])

    def test_duplicate_nonvehicle_is_detected(self):
        v,g=inputs();h=combine(v,g);h['frames'][0]['objects'].append(copy.deepcopy(h['frames'][0]['objects'][1]))
        self.assertFalse(audit(g,h)['exactlyPreserved'])

    def test_misalignment_rejected(self):
        v,g=inputs();h=combine(v,g);h['frames'][0]['time']=2
        with self.assertRaises(ValueError):audit(g,h)


if __name__=='__main__':unittest.main()
