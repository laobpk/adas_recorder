import copy
import unittest
from check_vehicle_threshold import sweep
import test_selected_vehicles


class ThresholdTests(unittest.TestCase):
    def setUp(self):
        fixture=test_selected_vehicles.SelectedTests();fixture.setUp()
        self.run=fixture.run;self.run['params']={'threshold':.35}
        self.cases=[('test',fixture.data,self.run)]
        self.errors=[{'label':'not_motor_vehicle','score':.36}]

    def test_tradeoff_and_input_unchanged(self):
        before=copy.deepcopy(self.cases)
        rows=sweep(self.cases,self.errors,[.35,.4,.95])
        self.assertEqual([r['reviewedClassErrorsRetained'] for r in rows],[1,0,0])
        self.assertEqual([r['positiveGroups'][0]['matched'] for r in rows],[1,1,0])
        self.assertEqual(before,self.cases)

    def test_cannot_lower_below_source(self):
        with self.assertRaises(ValueError):sweep(self.cases,self.errors,[.2])

    def test_invalid_thresholds(self):
        for t in (float('nan'),-1,1.1):
            with self.assertRaises(ValueError):sweep(self.cases,self.errors,[t])

    def test_uncertain_is_not_class_error(self):
        with self.assertRaises(ValueError):sweep(self.cases,[{'label':'uncertain','score':.4}],[.4])


if __name__=='__main__':unittest.main()
