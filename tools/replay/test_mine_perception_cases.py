import copy
import unittest

from mine_perception_cases import select_cases


def run(times, class_id=9):
    return {'status':'complete', 'imageSize':[1280,720], 'frames':[
        {'time':t,'objects':[{'classId':class_id,'score':.5,'box':[.4,.4,.42,.43]}]} for t in times]}


class MiningTests(unittest.TestCase):
    def test_deduplicate_and_immutable(self):
        data=run([0,.2,.4,2.1]); original=copy.deepcopy(data)
        self.assertEqual(len(select_cases(data)),2)
        self.assertEqual(data,original)

    def test_limit(self):
        self.assertEqual(len(select_cases(run([0,3,6]),limit=2)),2)

    def test_no_vehicle_claim_without_night(self):
        self.assertEqual(select_cases(run([0,.2,.4],2)),[])

    def test_isolated_small_vehicle(self):
        data=run([0,.2,.4],2)
        data['frames'][0]['objects']=[]
        data['frames'][2]['objects']=[]
        result=select_cases(data,True)
        self.assertEqual(result[0]['kind'],'small_vehicle_isolated_box')

    def test_invalid_run(self):
        data=run([0]);data['status']='running'
        with self.assertRaises(ValueError):select_cases(data)

    def test_large_vehicle_opt_in(self):
        data=run([0,.2,.4],2)
        data['frames'][0]['objects']=[]
        data['frames'][2]['objects']=[]
        data['frames'][1]['objects'][0]['box']=[.4,.4,.6,.6]
        original=copy.deepcopy(data)
        self.assertEqual(select_cases(data,True),[])
        result=select_cases(data,True,all_vehicle_sizes=True)
        self.assertEqual(result[0]['kind'],'vehicle_isolated_box')
        self.assertAlmostEqual(result[0]['widthPixels'],256)
        self.assertEqual(data,original)

    def test_all_sizes_still_requires_night_opt_in(self):
        self.assertEqual(select_cases(run([0,.2,.4],2),all_vehicle_sizes=True),[])

    def test_balanced_windows(self):
        data=run([0,2.1,4.2,5.1,10.1])
        result=select_cases(data,limit=3,balanced_time=True)
        self.assertEqual([c['time'] for c in result],[0,5.1,10.1])


if __name__=='__main__':unittest.main()
