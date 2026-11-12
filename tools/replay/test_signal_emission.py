import unittest
import cv2
import numpy as np
from signal_emission import emission_evidence


class EmissionTests(unittest.TestCase):
    def test_local_lamp_and_broad_background(self):
        for color,name in [((255,0,0),'red'),((0,255,0),'green'),((255,255,0),'yellow')]:
            rgb=np.zeros((60,40,3),np.uint8)
            cv2.circle(rgb,(20,30),6,color,-1)
            result=emission_evidence(rgb)
            self.assertEqual(result['colorCue'],name)
            self.assertEqual(result['signalState'],'unknown')
            self.assertEqual(emission_evidence(np.full_like(rgb,color))['colorCue'],'unknown')

    def test_edge_and_mixed_abstain(self):
        rgb=np.zeros((60,60,3),np.uint8)
        cv2.circle(rgb,(0,30),6,(0,255,0),-1)
        self.assertEqual(emission_evidence(rgb)['colorCue'],'unknown')
        rgb[:]=0
        cv2.circle(rgb,(20,20),6,(255,0,0),-1)
        cv2.circle(rgb,(40,40),6,(0,255,0),-1)
        self.assertEqual(emission_evidence(rgb)['colorCue'],'unknown')


if __name__=='__main__': unittest.main()
