import copy
import unittest
from review_detection_gap import review, context_predictions


def fixture():
    return {'sessionId':'s','runId':'r','sourceSignature':{},'events':[
        {'beforeTime':1,'afterTime':2,'beforeBox':[.1,.1,.2,.2],'afterBox':[.1,.1,.2,.2]}]}


class ReviewTests(unittest.TestCase):
    def test_context_keeps_detection_outside_reference(self):
        objects=[{'classId':2,'box':[.5,.5,.7,.7],'score':.8}]
        rows=context_predictions(objects,[.2,.2,.3,.3],[.1,.1,.8,.8],'motor_vehicle')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['referenceIou'],0)
        self.assertEqual(rows[0]['objectIndex'],0)

    def test_context_filters_group_and_crop_not_source_index(self):
        objects=[{'classId':2,'box':[.8,.8,.9,.9],'score':.8},
                 {'classId':0,'box':[.2,.2,.3,.3],'score':.7}]
        rows=context_predictions(objects,[.2,.2,.3,.3],[.1,.1,.5,.5],'person')
        self.assertEqual([r['objectIndex'] for r in rows],[1])
        self.assertEqual(context_predictions(objects,[.2,.2,.3,.3],[.1,.1,.5,.5],'motor_vehicle'),[])

    def test_occlusion_not_full_occlusion(self):
        data=fixture();original=copy.deepcopy(data)
        result=review(data,0,'occlusion_reported','Some occlusion','user')
        self.assertEqual(result['frameVisibilityLabels'],[])
        self.assertFalse(result['eligibleForMissScoring'])
        self.assertEqual(data,original)

    def test_visible_report_still_not_truth(self):
        self.assertFalse(review(fixture(),0,'visible_reported','Visible in sample','assistant')['eligibleForMissScoring'])

    def test_bad_index(self):
        with self.assertRaises(ValueError):review(fixture(),-1,'uncertain','note','user')

    def test_no_silent_visibility_guess(self):
        with self.assertRaises(ValueError):review(fixture(),0,'fully_occluded','note','user')


if __name__=='__main__':unittest.main()
