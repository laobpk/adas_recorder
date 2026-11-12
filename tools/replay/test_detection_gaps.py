import copy
import unittest
from mine_detection_gaps import mine


def fixture():
    return {'id':'r','sessionId':'s','sourceSignature':{},'status':'complete','params':{'fps':5},
            'frames':[{'time':i*.2,'objects':[{'classId':2,'box':[.4,.4,.5,.6],'score':.8,'trackId':str(i)}]}
                      for i in range(5)]}


class GapTests(unittest.TestCase):
    def test_id_changes_not_gaps(self):
        self.assertEqual(mine(fixture())['events'],[])

    def test_missing_samples_immutable(self):
        run=fixture()
        for f in run['frames'][1:4]:f['objects']=[]
        original=copy.deepcopy(run)
        event=mine(run)['events'][0]
        self.assertEqual(event['missingSamples'],3)
        self.assertAlmostEqual(event['missingSampleSpanSeconds'],.4)
        self.assertAlmostEqual(event['bracketSpanSeconds'],.8)
        self.assertFalse(event['groundTruth'])
        self.assertEqual(run,original)

    def test_one_sample_not_claimed_duration(self):
        run=fixture();run['frames'][1]['objects']=[]
        self.assertEqual(mine(run)['events'][0]['missingSampleSpanSeconds'],0)

    def test_discontinuous_sampling_not_bridged(self):
        run=fixture();run['frames'][1]['objects']=[]
        for f in run['frames'][2:]:f['time']+=1
        self.assertEqual(mine(run)['events'],[])

    def test_end_unresolved_not_miss(self):
        run=fixture()
        for f in run['frames'][1:]:f['objects']=[]
        result=mine(run)
        self.assertEqual(result['events'],[])
        self.assertEqual(result['summary']['unclosedAbsenceStarts'],1)

    def test_category_change_not_vehicle_evidence(self):
        run=fixture();run['frames'][1]['objects'][0]['classId']=9
        self.assertEqual(mine(run)['events'][0]['missingSamples'],1)

    def test_same_group_labels_do_not_break(self):
        run=fixture();run['frames'][1]['objects'][0]['classId']=7
        self.assertEqual(mine(run)['events'],[])

    def test_bad_time(self):
        run=fixture();run['frames'][1]['time']=0
        with self.assertRaises(ValueError):mine(run)


if __name__=='__main__':unittest.main()
