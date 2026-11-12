import copy
import unittest
from attach_tracking import attach


def fixture():
    run={'id':'a','sessionId':'s','sourceSignature':{},'status':'complete',
         'frames':[{'time':1,'objects':[{'classId':2,'score':.5},{'classId':9}]}]}
    side={'parentRunId':'a','sessionId':'s','sourceSignature':{},'library':'test','version':'0',
          'policy':{},'inputJsonSha256':'hash','frames':[{'time':1,'vehicles':[{'objectIndex':0,'trackId':'0:1'}]}]}
    return run,side


class AttachTests(unittest.TestCase):
    def test_preserve_original(self):
        run,side=fixture();original=copy.deepcopy(run)
        result=attach(run,side)
        self.assertEqual(run,original)
        self.assertEqual(result['frames'][0]['objects'][0].pop('trackId'),'0:1')
        self.assertEqual(result['frames'],run['frames'])

    def test_unassigned_retained(self):
        run,side=fixture();side['frames'][0]['vehicles'][0]['trackId']=None
        result=attach(run,side)
        self.assertEqual(len(result['frames'][0]['objects']),2)
        self.assertIsNone(result['frames'][0]['objects'][0]['trackId'])

    def test_missing_observation(self):
        run,side=fixture();side['frames'][0]['vehicles']=[]
        with self.assertRaises(ValueError):attach(run,side)

    def test_wrong_timestamp(self):
        run,side=fixture();side['frames'][0]['time']=2
        with self.assertRaises(ValueError):attach(run,side)

    def test_invalid_id(self):
        run,side=fixture();side['frames'][0]['vehicles'][0]['trackId']='bad'
        with self.assertRaises(ValueError):attach(run,side)

    def test_duplicate_id(self):
        run,side=fixture();run['frames'][0]['objects'].append({'classId':2})
        side['frames'][0]['vehicles'].append({'objectIndex':2,'trackId':'0:1'})
        with self.assertRaises(ValueError):attach(run,side)


if __name__=='__main__':unittest.main()
