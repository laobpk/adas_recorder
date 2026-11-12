import unittest
from pathlib import Path
from temporal_sign_replay import read

class DualWindowTests(unittest.TestCase):
    def test_registered_real_window_and_missing_samples(self):
        root=Path(__file__).resolve().parents[3]
        snapshots=read(root,'20261022_073907')['snapshots']
        self.assertEqual(len(snapshots),26)
        self.assertEqual([s['time'] for s in snapshots],sorted(s['time'] for s in snapshots))
        dual=[s for s in snapshots if 539<=s['time']<543]
        self.assertEqual(len(dual),13)
        self.assertEqual(sorted(i['value'] for i in dual[4]['items']),[40,80])
        self.assertEqual(dual[5]['items'],[])
        self.assertEqual([(i['value'],i['count']) for i in dual[6]['items']],[(80,1)])
        self.assertTrue(all(i['count']==1 for s in dual for i in s['items']))
        self.assertTrue(all(i['expiresAt']<=s['time']+.800001 for s in dual for i in s['items']))

if __name__=='__main__':unittest.main()
