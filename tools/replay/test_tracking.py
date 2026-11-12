import copy
import unittest
from run_tracking import track


def fixture():
    return {'status':'complete','params':{'fps':5},'imageSize':[1280,720],
            'frames':[{'time':i*.2,'objects':[{'classId':2,'score':.9,'box':[.3,.3,.4,.4]}]}
                      for i in range(8)]}


class TrackingTests(unittest.TestCase):
    def test_stable_identity_and_preservation(self):
        data=fixture();original=copy.deepcopy(data)
        result=track(data)
        self.assertEqual(result['summary']['tracklets'],1)
        self.assertEqual(result['summary']['assignedObservations'],8)
        self.assertEqual(data,original)

    def test_gap_has_no_synthetic_box(self):
        data=fixture();data['frames'][3]['objects']=[]
        result=track(data)
        self.assertEqual(result['frames'][3]['vehicles'],[])
        self.assertEqual(result['summary']['vehicleObservations'],7)
        self.assertEqual(result['summary']['sameIdAcrossSampleGaps'],1)

    def test_reset_distinct_ids(self):
        data=fixture()
        for frame in data['frames'][4:]:frame['time']+=2
        result=track(data)
        self.assertEqual(result['summary']['resets'],1)
        self.assertNotEqual(result['frames'][0]['vehicles'][0]['trackId'],
                            result['frames'][4]['vehicles'][0]['trackId'])

    def test_nonvehicles_ignored_original_index_preserved(self):
        data=fixture()
        for frame in data['frames']:frame['objects'].insert(0,{'classId':9})
        result=track(data)
        self.assertTrue(all(f['vehicles'][0]['objectIndex']==1 for f in result['frames']))

    def test_unassigned_preserved(self):
        data=fixture()
        for frame in data['frames']:frame['objects'][0]['score']=.15
        result=track(data)
        self.assertEqual(result['summary']['unassignedObservations'],8)

    def test_invalid_time(self):
        data=fixture();data['frames'][1]['time']=0
        with self.assertRaises(ValueError):track(data)

    def test_invalid_box(self):
        data=fixture();data['frames'][0]['objects'][0]['box']=[0,0,0,1]
        with self.assertRaises(ValueError):track(data)

    def test_empty_frames(self):
        data=fixture()
        for frame in data['frames']:frame['objects']=[]
        self.assertEqual(track(data)['summary']['vehicleObservations'],0)

    def test_two_vehicles_unique_ids(self):
        data=fixture()
        for frame in data['frames']:
            frame['objects'].append({'classId':7,'score':.9,'box':[.6,.3,.7,.4]})
        result=track(data)
        self.assertEqual(result['summary']['tracklets'],2)
        for frame in result['frames']:
            self.assertEqual(len({o['trackId'] for o in frame['vehicles']}),2)

    def test_repeatable(self):
        self.assertEqual(track(fixture()),track(fixture()))


if __name__=='__main__':unittest.main()
