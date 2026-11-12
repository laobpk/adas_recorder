import copy
import unittest
from compare_tracking_rates import compare, subsample


def fixture():
    return {'id':'dense','status':'complete','sourceSignature':{'test':1},
            'params':{'fps':15,'start':0},'frames':[
                {'time':i/15,'objects':[{'classId':2,'box':[.1,.1,.2,.2],'score':.8}]} for i in range(15)]}


def side(run):
    return {'parentRunId':run['id'],'summary':{},'frames':[
        {'time':f['time'],'vehicles':[{'objectIndex':0,'trackId':'a'}]} for f in run['frames']]}


class RateTests(unittest.TestCase):
    def test_exact_subsample_immutable(self):
        dense=fixture();original=copy.deepcopy(dense)
        sparse=subsample(dense)
        self.assertEqual(sparse['frames'],dense['frames'][::3])
        self.assertEqual(dense,original)

    def test_compare_assignment_not_ids(self):
        dense=fixture();sparse=subsample(dense)
        a,b=side(dense),side(sparse)
        b['frames'][0]['vehicles'][0]['trackId']=None
        b['frames'][1]['vehicles'][0]['trackId']='other-id'
        result=compare(dense,sparse,a,b)
        self.assertEqual(result['counts']['denseOnlyAssigned'],1)
        self.assertEqual(result['counts']['bothAssigned'],4)

    def test_changed_predictions_rejected(self):
        dense=fixture();sparse=subsample(dense)
        sparse['frames'][0]['objects'][0]['score']=.5
        with self.assertRaises(ValueError):compare(dense,sparse,side(dense),side(sparse))

    def test_wrong_sidecar_rejected(self):
        dense=fixture();sparse=subsample(dense)
        a=side(dense);a['frames'][0]['time']=9
        with self.assertRaises(ValueError):compare(dense,sparse,a,side(sparse))

    def test_invalid_time_rejected(self):
        dense=fixture();dense['frames'][1]['time']=0
        with self.assertRaises(ValueError):subsample(dense)


if __name__=='__main__':unittest.main()
