import json
import tempfile
import threading
import urllib.error
import urllib.request
import unittest
from pathlib import Path

import lane_check
from perception import write_json


def sample(identifier, boxes):
    return {'id': identifier, 'sessionId': 's', 'status': 'confirmed', 'exhaustive': True,
            'reviewer': 't', 'objects': [{'classId': 2, 'box': box} for box in boxes]}


class LaneCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        folder = self.root / 'adas-recorder/reports/20261104_phone_eval'
        (folder / 'corridor-v2').mkdir(parents=True)
        (folder / 'a-01.png').write_bytes(b'png')
        write_json(folder / 'annotations.json', {'samples': [
            sample('a-01', [[.1, .1, .3, .3], [.6, .1, .62, .12]]),
            sample('a-02', [[.1, .1, .3, .3]]),
        ]})
        lines = {'left': {'slope': -.5, 'intercept': .625}, 'right': {'slope': 2.0, 'intercept': -.4}}
        write_json(folder / 'corridor-v2' / 'corridor-v2.json', {'samples': [
            {'sample': 'a-01', 'accepted': True, 'lines': lines, 'support': 4},
            {'sample': 'a-02', 'accepted': False},
        ]})
        self.folder = folder
        self.payload = {
            'id': 'a-01',
            'left': {'verdict': 'ok'},
            'right': {'verdict': 'drawn', 'points': [[0.55, 0.62], [0.62, 0.80]]},
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_asset_rejects_escape_and_unlisted_image(self):
        folder = self.root / 'adas-recorder/reports/20261104_phone_eval'
        (folder / 'unlisted.png').write_bytes(b'not a sample')
        for name in ('../outside', '..\\outside', 'C:outside', 'unlisted'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                lane_check.asset(self.root, 'corridor-v2', name)

    def test_boolean_coordinate_rejected(self):
        with self.assertRaises(ValueError):
            lane_check.clean_side('left', {'verdict':'drawn','points':[[True,0.62],[0.5,0.8]]})

    def test_read_only_accepted_frames_and_near_vehicles(self):
        data = lane_check.read(self.root, 'corridor-v2')
        self.assertEqual([frame['id'] for frame in data['frames']], ['a-01'])
        self.assertEqual(len(data['frames'][0]['vehicles']), 1)  # the 12 px box is below the near threshold
        self.assertEqual(data['judged'], 0)

    def test_save_per_side_and_validation(self):
        result = lane_check.save(self.root, 'corridor-v2', self.payload)
        self.assertEqual(result['judged'], 1)
        data = lane_check.read(self.root, 'corridor-v2')
        self.assertEqual(data['frames'][0]['left']['verdict'], 'ok')
        self.assertEqual(data['frames'][0]['right']['verdict'], 'drawn')
        self.assertEqual(len(data['frames'][0]['right']['points']), 2)
        with self.assertRaises(ValueError):
            lane_check.save(self.root, 'corridor-v2', {'id': 'a-01', 'left': {'verdict': 'ok'}})
        with self.assertRaises(ValueError):
            lane_check.save(self.root, 'corridor-v2', dict(self.payload, left={'verdict': 'maybe'}))
        with self.assertRaises(ValueError):
            lane_check.save(self.root, 'corridor-v2', dict(self.payload, right={'verdict': 'drawn', 'points': [[.5, .5]]}))
        with self.assertRaises(ValueError):
            lane_check.read(self.root, 'unknown-run')

    def test_lane_change_frame_can_skip_boundaries(self):
        lane_check.save(self.root, 'corridor-v2', {'id': 'a-01', 'laneChange': True})
        data = lane_check.read(self.root, 'corridor-v2')
        frame = data['frames'][0]
        self.assertTrue(frame['laneChange'])
        self.assertEqual(data['judged'], 1)
        self.assertEqual(frame['left']['verdict'], 'unsure')

    def test_legacy_five_way_entry_is_converted(self):
        write_json(self.folder / 'corridor-v2' / 'lane-check.json',
                   {'run': 'corridor-v2', 'frames': {'a-01': {'verdict': 'correct'}}})
        data = lane_check.read(self.root, 'corridor-v2')
        self.assertEqual(data['frames'][0]['left']['verdict'], 'ok')
        self.assertEqual(data['frames'][0]['right']['verdict'], 'ok')

    def test_http_roundtrip(self):
        from server import make_server
        server = make_server(self.root, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base + '/api/lane-check?run=corridor-v2') as response:
                self.assertEqual(len(json.load(response)['frames']), 1)
            with urllib.request.urlopen(base + '/lane-check-image/a-01?run=corridor-v2') as response:
                self.assertEqual(response.read(), b'png')
            request = urllib.request.Request(base + '/api/lane-check/a-01?run=corridor-v2',
                                             data=json.dumps(self.payload).encode(),
                                             headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(json.load(response)['left']['verdict'], 'ok')
            bad = urllib.request.Request(base + '/api/lane-check/a-01?run=corridor-v2',
                                         data=json.dumps({'id': 'a-01', 'left': {'verdict': 'ok'}}).encode(),
                                         headers={'Content-Type': 'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(bad)
            self.assertEqual(error.exception.code, 422)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
