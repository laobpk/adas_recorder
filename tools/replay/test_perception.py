import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import av
import numpy as np
import perception as p
from server import make_server


class PerceptionTests(unittest.TestCase):
    def test_validation(self):
        for payload in ({'start': -1}, {'fps': True}, {'threshold': float('nan')},
                        {'seconds': 61}, {'roiTop': .7, 'roiBottom': .72}):
            with self.assertRaises(ValueError):
                p.validate(payload)
        self.assertEqual(p.validate({})['fps'], 5)

    def test_preprocessing_and_boxes(self):
        rgb = np.zeros((720, 1280, 3), np.uint8)
        a, centered = p.letterbox(rgb, True)
        b, corner = p.letterbox(rgb, False)
        self.assertEqual(centered, (.5, 0, 140, 640, 360))
        self.assertEqual(corner, (.5, 0, 0, 640, 360))
        self.assertTrue((a[:140] == 114).all())
        self.assertTrue((b[360:] == 114).all())
        boxes = np.array([[320, 180, 320, 180]]*3, dtype=np.float32)
        result = p.normalized_boxes(boxes, np.array([.9,.8,.7]), np.array([2,2,0]), (1280,720),corner,.35)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['box'], [.25,.25,.75,.75])
        json.dumps(result, allow_nan=False)
        self.assertEqual(p.normalized_boxes(boxes, np.zeros(3), np.array([2,2,0]),(1280,720),corner,.35), [])

    def test_lane_crop(self):
        seg = np.zeros((1,2,640,640),np.float32)
        seg[:,1,140:500,200:210] = 1
        polygons, coverage = p.lane_polygons(seg, (.5,0,140,640,360), .4,.8)
        self.assertGreater(coverage,0)
        self.assertTrue(polygons)
        self.assertTrue(all(.4 <= y <= .8 for polygon in polygons for x,y in polygon))
        self.assertEqual(p.lane_polygons(seg*0,(.5,0,140,640,360),0,1), ([],0))

    def test_job_http_and_source_guard(self):
        class FakeEngine:
            model_info = {'test': 'synthetic'}
            def infer(self, rgb, params):
                return {'objects': [], 'lanes': [], 'lanePixelFraction': 0, '_roadMask': np.ones((48,64),np.uint8), 'roadContext': {'polygons': [], 'coverage': 1}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root/'fixture'
            folder.mkdir()
            (folder/'session.json').write_text('{}')
            models = root/'models'
            models.mkdir()
            for name in ('yolop-640.onnx', 'yolox.onnx'):
                (models/name).touch()
            with av.open(str(folder/'camera.mp4'), 'w') as container:
                stream = container.add_stream('libx264', rate=10)
                stream.width,stream.height,stream.pix_fmt = 64,48,'yuv420p'
                for i in range(20):
                    frame=av.VideoFrame.from_ndarray(np.zeros((48,64,3),np.uint8),format='rgb24')
                    for packet in stream.encode(frame): container.mux(packet)
                for packet in stream.encode(): container.mux(packet)
            server=make_server(root,0)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            base=f'http://127.0.0.1:{server.server_port}/api/perception/fixture'
            def post(payload, origin=None):
                headers={'Content-Type':'application/json'}
                if origin: headers['Origin']=origin
                return urlopen(Request(base,data=json.dumps(payload).encode(),headers=headers))
            try:
                with patch.object(p,'COMBINED_ENGINE',FakeEngine()), patch.object(p,'MODELS',models):
                    with post({'pipeline':'combined','start': .5, 'seconds':1, 'fps':5}) as response: job=json.load(response)
                    deadline=time.monotonic()+10
                    while time.monotonic()<deadline:
                        with urlopen(base) as response: jobs=json.load(response)
                        if jobs[0]['status'] not in ('queued','running'): break
                        time.sleep(.02)
                    self.assertEqual(jobs[0]['status'],'complete')
                    with urlopen(base+'/'+job['id']) as response: result=json.load(response)
                    self.assertEqual(len(result['frames']),5)
                    self.assertTrue(all(.5<=f['time']<1.5 for f in result['frames']))
                    self.assertFalse(result['calibrationRequired'])
                    self.assertEqual(result['timing']['sampleCount'],5)
                    self.assertEqual(result['analysisCoverage']['road'],'requested_samples')
                    self.assertTrue(all('_roadMask' not in f and 'attentionEvidence' in f for f in result['frames']))
                with self.assertRaises(HTTPError) as error: post({},'http://bad.invalid')
                self.assertEqual(error.exception.code,403)
                with urlopen(base.rsplit('/api/',1)[0]+'/api/request-token') as response:
                    token=json.load(response)['token']
                    self.assertEqual(response.headers['Cache-Control'],'no-store')
                for supplied,expected_code in [(token,422),('wrong',403)]:
                    with self.assertRaises(HTTPError) as error:
                        urlopen(Request(base,data=b'{"seconds":99}',headers={'Content-Type':'application/json','Origin':'null','X-Replay-Token':supplied}))
                    self.assertEqual(error.exception.code,expected_code)
                with self.assertRaises(HTTPError) as error: post({'seconds':99})
                self.assertEqual(error.exception.code,422)
                with self.assertRaises(HTTPError): urlopen(base+'/not-a-uuid')
                (folder/'session.json').write_text('{"changed":true}')
                with self.assertRaises(ValueError): p.read_result(root,'fixture',job['id'])
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_cancel_is_scoped(self):
        identifier='f0a093de-a2eb-4d16-8020-19a3bd1bfc51'
        stop=threading.Event()
        with patch.dict(p.ACTIVE, {identifier: ('root','session',stop)},clear=True):
            with self.assertRaises(ValueError): p.cancel(Path('root'),'other',identifier)
            self.assertFalse(stop.is_set())
            p.cancel(Path('root'),'session',identifier)
            self.assertTrue(stop.is_set())


if __name__ == '__main__':
    unittest.main()
