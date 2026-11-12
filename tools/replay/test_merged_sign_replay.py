import unittest
from merged_sign_replay import timeline,read


def row(t=1,value=60,sources=2):
    return dict(time=t,value=value,sourceCount=sources,rawIntegerReading=60,
                reason='joint_candidate' if value else 'type_conflict',modelLabels=['P-127'])


class ReplayTests(unittest.TestCase):
    def test_sources_count_as_single_frame(self):
        self.assertEqual(timeline([row()])[0]['items'][0]['count'],1)

    def test_simultaneous_signs_separate(self):
        snap=timeline([row(value=40),row()])[0]
        self.assertEqual([i['value'] for i in snap['items']],[40,60])
        self.assertEqual([i['position'] for i in snap['items']],[1,2])

    def test_conflict_not_restored_from_previous_or_future(self):
        snaps=timeline([row(),row(2,None),row(3)])
        self.assertEqual(snaps[1]['items'],[])
        self.assertEqual(snaps[1]['decisions'][0]['reason'],'type_conflict')
        self.assertEqual(snaps[0]['items'][0]['expiresAt'],1.8)

    def test_unknown_session_empty(self):
        self.assertEqual(read('missing','other')['snapshots'],[])


if __name__=='__main__':unittest.main()
