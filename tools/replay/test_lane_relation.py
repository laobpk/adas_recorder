import copy
import unittest
from lane_relation import describe


class LaneTests(unittest.TestCase):
    def setUp(self):
        self.s=dict(status='observed',sourceTime=1,frame=dict(lanes=[[[.29,.45],[.3,.45],[.3,.85],[.29,.85]],[[.7,.45],[.71,.45],[.71,.85],[.7,.85]]],objects=[]))
    def check(self,box):
        self.s['frame']['objects']=[dict(classId=2,box=box)]
        return describe(self.s)['items'][0]
    def test_relations(self):
        for box,r in [([.4,.4,.6,.7],'inside_pair'),([.1,.4,.2,.7],'left_of_pair'),([.8,.4,.9,.7],'right_of_pair'),([.2,.4,.4,.7],'crosses_boundary')]:
            self.assertEqual(self.check(box)['relation'],r)
    def test_no_extrapolation(self):self.assertEqual(self.check([.4,.4,.6,.9])['relation'],'unknown')
    def test_missing(self):
        self.s['frame']['lanes'].pop();self.assertEqual(self.check([.4,.4,.6,.7])['relation'],'unknown')
    def test_center_ambiguity(self):
        self.s['frame']['lanes'].append([[.49,.45],[.51,.45],[.51,.85],[.49,.85]])
        self.assertEqual(self.check([.4,.4,.6,.7])['relation'],'unknown')
    def test_local_gap(self):
        self.s['frame']['lanes'][0]=[[.29,.69],[.3,.69],[.3,.85],[.29,.85]]
        self.assertEqual(self.check([.4,.4,.6,.695])['relation'],'unknown')
    def test_input_and_unknown_meaning(self):
        self.check([.4,.4,.6,.7]);old=copy.deepcopy(self.s);r=describe(self.s)
        self.assertEqual(old,self.s);self.assertEqual(r['items'][0]['egoLane'],'unknown')
    def test_stale(self):self.assertEqual(describe(dict(status='unknown',reason='expired'))['items'],[])

if __name__=='__main__':unittest.main()
