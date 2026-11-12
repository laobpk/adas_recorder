import copy
import unittest
from group_sign_observations import group_observations,reading,state_at


def obs(t,value=60,box=None,identifier=None):
    return {'time':t,'value':value,'sessionId':'s','caseId':identifier or str(t),'box':box or [.2,.2,.25,.25]}


class GroupTests(unittest.TestCase):
    def test_scales_not_frames(self):
        variants=[{'readings':[{'integerReading':60,'score':.99}]}]*2
        self.assertEqual(reading(variants),(60,'single_value'))
        g=group_observations([obs(1)])['groups'][0]
        self.assertEqual(state_at(g,1),'single_reading')

    def test_conflict_not_majority(self):
        self.assertEqual(reading([{'readings':[{'integerReading':60,'score':.99},{'integerReading':40,'score':.98}]}]),(None,'conflict'))

    def test_three_values_separate(self):
        r=group_observations([obs(0,80),obs(.5,80),obs(1,60),obs(1.5,60),obs(2,40),obs(2.5,40)])
        self.assertEqual([(g['value'],len(g['observations'])) for g in r['groups']],[(80,2),(60,2),(40,2)])

    def test_stale_boundary_and_no_future(self):
        g=group_observations([obs(1),obs(1.5)])['groups'][0]
        self.assertEqual(state_at(g,1.5),'repeated_reading')
        self.assertEqual(state_at(g,g['expiresAt']),'expired')
        with self.assertRaises(ValueError):state_at(g,1)

    def test_gap_or_far_target_splits(self):
        self.assertEqual(len(group_observations([obs(1),obs(2)])['groups']),2)
        self.assertEqual(len(group_observations([obs(1),obs(1.5,box=[.8,.8,.85,.85])])['groups']),2)

    def test_unknown_interrupts(self):
        r=group_observations([obs(1),obs(1.2,None),obs(1.4)])
        self.assertEqual(len(r['groups']),2)
        self.assertEqual(state_at(r['groups'][0],1.2),'expired')

    def test_same_time_not_repeated_evidence(self):
        r=group_observations([obs(1,identifier='a'),obs(1,identifier='b')])
        self.assertTrue(all(len(g['observations'])==1 for g in r['groups']))

    def test_invalid_duplicate_and_immutability(self):
        source=[obs(1),obs(1.5)];before=copy.deepcopy(source)
        group_observations(source);self.assertEqual(source,before)
        with self.assertRaises(ValueError):group_observations([obs(1),obs(1)])
        self.assertIsNone(group_observations(source)['groups'][0]['effectiveSpeedLimitKmh'])


if __name__=='__main__':unittest.main()
