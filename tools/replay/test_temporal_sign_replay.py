import unittest
from temporal_sign_replay import present,read
from temporal_merged_signs import timeline
from test_temporal_merged_signs import row


class ReplayTests(unittest.TestCase):
    def test_reset_distinct_from_no_evidence(self):
        rows=[row(1),row(1.2,box=[.6,.1,.7,.2]),row(1.4,None,box=[.6,.1,.7,.2])]
        snaps=present(timeline(rows,[1,1.2,1.4]))
        self.assertEqual(snaps[1]['items'][0]['continuity'],'spatial_reset')
        self.assertEqual(snaps[1]['items'][0]['value'],60)
        self.assertEqual(snaps[2]['items'],[])
        self.assertIn('累计中断',snaps[2]['summary'])

    def test_empty_frame_has_expiring_summary(self):
        snap=present(timeline([], [1]))[0]
        self.assertEqual(snap['expiresAt'],1.8)
        self.assertEqual(snap['items'],[])

    def test_rejection_expires_and_prefix_unchanged(self):
        rows=[row(1),row(1.2,None),row(1.4)]
        snaps=present(timeline(rows,[1,1.2,1.4]))
        self.assertEqual(snaps[:2],present(timeline(rows[:2],[1,1.2])))
        self.assertEqual(snaps[1]['decisions'][0]['expiresAt'],2.)

    def test_unregistered(self):
        self.assertEqual(read('missing','other')['snapshots'],[])


if __name__=='__main__':unittest.main()
