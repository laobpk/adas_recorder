import copy
import unittest
from audit_tracking_changes import audit
from test_tracking_rates import fixture,side
from compare_tracking_rates import subsample


class ChangeTests(unittest.TestCase):
    def setup_data(self):
        dense=fixture();dense['imageSize']=[1280,720]
        sparse=subsample(dense)
        return dense,sparse,side(dense),side(sparse)

    def test_same_ids_no_conflict(self):
        data=self.setup_data();original=copy.deepcopy(data)
        result=audit(*data)
        self.assertEqual(result['regressions'],[])
        self.assertEqual(result['denseIdToMultipleSparseIds'],[])
        self.assertEqual(data,original)

    def test_split_candidate_not_truth(self):
        dense,sparse,dt,st=self.setup_data()
        dt['frames'][3]['vehicles'][0]['trackId']='second'
        result=audit(dense,sparse,dt,st)
        self.assertEqual(len(result['sparseIdToMultipleDenseIds']),1)
        self.assertEqual(result['regressions'],[])

    def test_merge_candidate(self):
        dense,sparse,dt,st=self.setup_data()
        st['frames'][1]['vehicles'][0]['trackId']='second'
        self.assertEqual(len(audit(dense,sparse,dt,st)['denseIdToMultipleSparseIds']),1)

    def test_regression_and_gain(self):
        dense,sparse,dt,st=self.setup_data()
        dt['frames'][0]['vehicles'][0]['trackId']=None
        st['frames'][1]['vehicles'][0]['trackId']=None
        result=audit(dense,sparse,dt,st)
        self.assertEqual(len(result['regressions']),1)
        self.assertEqual(len(result['gains']),1)
        self.assertEqual(result['regressionWidthBuckets']['atLeast32'],1)


if __name__=='__main__':unittest.main()
