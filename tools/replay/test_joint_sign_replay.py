import unittest
from joint_sign_replay import deduplicate,causal,read


def observation(t=1.,identifier='a',value=80):
    return dict(sessionId='s',caseId=identifier,time=t,imageSha256='image',box=[.1,.1,.2,.2],
                value=value,rawIntegerReading=value,reason='joint_candidate' if value else 'ocr_insufficient',modelLabels=['P-127'])


class ReplayTests(unittest.TestCase):
    def test_duplicate_sources_only_one_frame(self):
        row=observation()
        result=deduplicate([(0,[row]),(2,[row,observation(1.5,'b')])])
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]['caseId'],'2:a')
        snaps=causal(result)
        self.assertEqual(snaps[0]['items'][0]['count'],1)
        self.assertEqual(snaps[1]['items'][0]['count'],2)

    def test_rejection_not_future_and_expires(self):
        snaps=causal([observation(),observation(1.5,'b',None)])
        self.assertEqual(snaps[0]['decisions'][0]['reason'],'joint_candidate')
        self.assertEqual(snaps[1]['items'],[])
        self.assertEqual(snaps[1]['decisions'][0]['reason'],'ocr_insufficient')
        self.assertEqual(snaps[1]['decisions'][0]['expiresAt'],2.3)

    def test_different_box_not_deduplicated(self):
        row=observation();other=dict(row,box=[.3,.3,.4,.4])
        self.assertEqual(len(deduplicate([(0,[row]),(2,[other])])),2)

    def test_unregistered_empty(self):
        self.assertEqual(read('missing','other')['snapshots'],[])


if __name__=='__main__':unittest.main()
