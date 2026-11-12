import unittest
from temporal_merged_signs import timeline


def row(t,value=60,box=None,sources=1):
    return dict(sessionId='s',time=t,value=value,rawIntegerReading=value,boxes=[box or [.1,.1,.2,.2]],
                sourceCount=sources,reason='joint_candidate' if value is not None else 'type_conflict')


class TemporalTests(unittest.TestCase):
    def test_multiple_sources_are_one_frame(self):
        snaps=timeline([row(1,sources=3),row(1.2,sources=2)],[1,1.2])
        self.assertEqual([s['items'][0]['count'] for s in snaps],[1,2])

    def test_conflict_breaks_continuity(self):
        snaps=timeline([row(1),row(1.2,None),row(1.4)],[1,1.2,1.4])
        self.assertEqual(snaps[1]['items'],[]);self.assertEqual(snaps[2]['items'][0]['count'],1)

    def test_missing_sample_breaks_continuity(self):
        snaps=timeline([row(1),row(1.4)],[1,1.2,1.4])
        self.assertEqual(snaps[1]['items'],[]);self.assertEqual(snaps[2]['items'][0]['count'],1)

    def test_distant_or_long_gap_starts_again(self):
        snaps=timeline([row(1),row(2),row(2.2,box=[.6,.1,.7,.2])],[1,2,2.2])
        self.assertEqual([s['items'][0]['count'] for s in snaps],[1,1,1])

    def test_neighbors_keep_separate_counts(self):
        rows=[]
        for t in [1,1.2]:rows.extend([row(t,40),row(t,60,box=[.6,.1,.7,.2])])
        self.assertEqual([(i['value'],i['count']) for i in timeline(rows,[1,1.2])[-1]['items']],[(40,2),(60,2)])

    def test_ambiguous_one_to_two_is_not_counted_twice(self):
        snaps=timeline([row(1),row(1.2),row(1.2,box=[.12,.1,.22,.2])],[1,1.2])
        self.assertEqual(snaps[-1]['items'],[])
        self.assertTrue(all(d['reason']=='temporal_ambiguity' for d in snaps[-1]['decisions']))

    def test_number_change_and_prefix(self):
        rows=[row(1),row(1.2,40),row(1.4,40)]
        full=timeline(rows,[1,1.2,1.4])
        self.assertEqual(full[:2],timeline(rows[:2],[1,1.2]))
        self.assertEqual([s['items'][0]['count'] for s in full],[1,1,2])

    def test_missing_timestamp_rejected(self):
        with self.assertRaises(ValueError):timeline([row(1)],[])


if __name__=='__main__':unittest.main()
