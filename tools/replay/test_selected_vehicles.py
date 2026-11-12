import copy
import unittest
from evaluate_selected_vehicles import evaluate


class SelectedTests(unittest.TestCase):
    def test_threshold_sensitivity_is_explicit(self):
        self.run['frames'][0]['objects']=[dict(self.obj,box=[.1,.1,.2,.3])]
        self.assertEqual(evaluate(self.data,self.run,.3)['matched'],1)
        self.assertEqual(evaluate(self.data,self.run,.7)['matched'],0)
        self.assertEqual(evaluate(self.data,self.run,.7)['iouThreshold'],.7)

    def test_invalid_threshold_rejected(self):
        for threshold in (0,-1,1.1,float('nan'),float('inf')):
            with self.subTest(threshold=threshold):
                with self.assertRaises(ValueError):evaluate(self.data,self.run,threshold)

    def setUp(self):
        self.obj={'classId':2,'box':[.1,.1,.3,.3],'score':.9}
        self.sample={'time':1.,'sessionId':'s','sourceSignature':{},'imageSize':[100,100],
                     'reviewer':'assistant','visibility':'visible','objects':[self.obj]}
        self.data={'scope':'selected_visible_motor_vehicles','samples':[self.sample]}
        self.run={'id':'r','status':'complete','sessionId':'s','sourceSignature':{},'imageSize':[100,100],
                  'frames':[{'time':1.,'objects':[self.obj]}]}

    def test_extra_predictions_are_not_false_positives(self):
        self.run['frames'][0]['objects'].append(dict(self.obj,box=[.5,.5,.8,.8]))
        result=evaluate(self.data,self.run)
        self.assertEqual(result['matched'],1)
        self.assertIsNone(result['falsePositives'])
        self.assertIsNone(result['precision'])

    def test_single_prediction_cannot_match_two_targets(self):
        self.sample['objects']=[self.obj,copy.deepcopy(self.obj)]
        self.assertEqual(evaluate(self.data,self.run)['unmatched'],1)

    def test_actual_absence(self):
        self.run['frames'][0]['objects']=[]
        self.assertEqual(evaluate(self.data,self.run)['unmatched'],1)

    def test_wrong_source_rejected(self):
        self.run['sourceSignature']={'changed':True}
        with self.assertRaises(ValueError):evaluate(self.data,self.run)

    def test_duplicate_and_missing_time_rejected(self):
        self.data['samples'].append(copy.deepcopy(self.sample))
        with self.assertRaises(ValueError):evaluate(self.data,self.run)
        self.data['samples'].pop();self.run['frames'][0]['time']=2
        with self.assertRaises(ValueError):evaluate(self.data,self.run)

    def test_uncertain_visibility_rejected(self):
        self.sample['visibility']='uncertain'
        with self.assertRaises(ValueError):evaluate(self.data,self.run)

    def test_input_unchanged(self):
        before=copy.deepcopy((self.data,self.run))
        evaluate(self.data,self.run)
        self.assertEqual(before,(self.data,self.run))


if __name__=='__main__':unittest.main()
