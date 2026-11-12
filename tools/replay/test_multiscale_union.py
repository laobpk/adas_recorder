import copy
import unittest
from experiment_multiscale_union import combine


class UnionTests(unittest.TestCase):
    def data(self):
        return {'id': 'a', 'sourceSignature': {}, 'modelSha256': {}, 'sessionId': 's', 'imageSize': [100,100],
                'frames': [{'time': 1, 'objects': [{'classId':2,'score':.7,'box':[.1,.1,.2,.2]}]}]}

    def test_cross_class_duplicate_and_immutable_input(self):
        a = self.data()
        b = copy.deepcopy(a)
        b['id'] = 'b'
        b['frames'][0]['objects'] = [
            {'classId':7,'score':.8,'box':[.1,.1,.2,.2],'detectionSource':'crop'},
            {'classId':2,'score':.6,'box':[.6,.6,.8,.8],'detectionSource':'crop'}]
        saved = copy.deepcopy(a)
        out = combine(a,b)
        self.assertEqual(out['unionAddedCount'],1)
        self.assertEqual(out['objectCount'],2)
        self.assertEqual(out['frames'][0]['objects'][0],a['frames'][0]['objects'][0])
        self.assertEqual(a,saved)

    def test_mismatched_frame_rejected(self):
        a,b = self.data(),self.data()
        b['frames'][0]['time'] = 2
        with self.assertRaises(ValueError):
            combine(a,b)


if __name__ == '__main__':
    unittest.main()
