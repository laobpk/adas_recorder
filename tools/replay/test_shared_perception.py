import unittest
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
from shared_perception import SharedEngine


class SharedTests(unittest.TestCase):
    def make_engine(self):
        engine = SharedEngine.__new__(SharedEngine)
        engine.lanes = Mock()
        engine.lanes.get_inputs.return_value = [SimpleNamespace(name='images')]
        lane = np.zeros((1, 2, 640, 640), dtype=np.float32)
        raw = np.zeros((1, 25200, 6), dtype=np.float32)
        raw[0, 0] = [320, 320, 100, 100, .9, .9]
        engine.lanes.run.return_value = (lane, raw)
        engine.infer_objects = Mock(return_value=[
            dict(classId=2, box=[.1,.1,.3,.3], score=.9),
            dict(classId=0, box=[.4,.4,.5,.7], score=.8)])
        return engine

    def test_shared_outputs_keep_nonvehicles_and_exclude_duplicate_vehicle(self):
        engine = self.make_engine()
        result = engine.infer(np.zeros((720,1280,3), np.uint8), dict(threshold=.35,roiTop=.35,roiBottom=.88))
        self.assertEqual([o['classId'] for o in result['objects']], [2,0])
        self.assertEqual(result['objects'][1]['box'], [.4,.4,.5,.7])
        self.assertEqual(result['objects'][0]['detectorSource'], 'yolop_vehicle')
        engine.lanes.run.assert_called_once()
        self.assertEqual(engine.lanes.run.call_args.args[0], ['lane_line_seg','det_out'])

    def test_combined_road_uses_same_inference(self):
        engine = self.make_engine()
        engine.include_road = True
        road = np.zeros((1,2,640,640),np.float32)
        road[:,1] = 1
        engine.lanes.run.return_value = (*engine.lanes.run.return_value, road)
        result = engine.infer(np.zeros((720,1280,3),np.uint8),dict(threshold=.35,roiTop=.35,roiBottom=.88))
        engine.lanes.run.assert_called_once()
        self.assertEqual(engine.lanes.run.call_args.args[0], ['lane_line_seg','det_out','drive_area_seg'])
        self.assertEqual(result['_roadMask'].shape,(360,640))
        self.assertEqual(result['roadContext']['coverage'],1)
        self.assertEqual([o['classId'] for o in result['objects']],[2,0])

    def test_invalid_segmentation_fails(self):
        engine = self.make_engine()
        engine.lanes.run.return_value[0][0,0,0,0] = np.nan
        with self.assertRaises(ValueError):
            engine.infer(np.zeros((720,1280,3),np.uint8), dict(threshold=.35,roiTop=.35,roiBottom=.88))
        engine.infer_objects.assert_not_called()


if __name__ == '__main__':
    unittest.main()
