import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import calibration
from server import make_server


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = {'profile': None, 'duration': 100, 'hasVideo': True}
        self.payload = {'vehicleId': 'lynkco_03', 'mountLabel': 'test', 'heightM': 1.2,
                        'referenceSeconds': 12}

    def test_revisions_and_unknowns(self):
        first = calibration.save(self.root, 'session', self.payload, self.data)
        second = calibration.save(self.root, 'session', self.payload, self.data)
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(first['mountId'], second['mountId'])
        self.assertIsNone(first['measurements']['yawRightDeg'])
        self.assertEqual(first['calibrationStatus'], 'uncalibrated')
        self.assertEqual(len(calibration.history(self.root, 'session')), 2)
        self.assertEqual(first, calibration.history(self.root, 'session')[-1])
        self.payload['mountLabel'] = 'moved'
        third = calibration.save(self.root, 'session', self.payload, self.data)
        self.assertNotEqual(first['mountId'], third['mountId'])

    def test_profile_lock_and_validation(self):
        for key, value in [('heightM', float('nan')), ('heightM', -1),
                           ('yawRightDeg', True), ('referenceSeconds', 101),
                           ('vehicleId', 'fake'), ('notes', 'x' * 2001)]:
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    calibration.save(self.root, 'session', dict(self.payload, **{key: value}), self.data)
        self.data['profile'] = {'vehicleId': 'lynkco_03', 'mountLabel': 'test', 'mountId': 'phone-id'}
        record = calibration.save(self.root, 'session', self.payload, self.data)
        self.assertEqual(record['mountId'], 'phone-id')
        with self.assertRaises(ValueError):
            calibration.save(self.root, 'session', dict(self.payload, vehicleId='toyota_levin_hybrid'), self.data)

    def test_http_save_and_origin(self):
        directory = self.root / 'session'
        directory.mkdir()
        original = json.dumps({'startedElapsedNs': 1, 'startedWallMs': 1})
        (directory / 'session.json').write_text(original)
        server = make_server(self.root, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            payload = dict(self.payload, referenceSeconds=None)
            for origin, expected in [(base, 200), ('https://example.com', 403)]:
                request = Request(base+'/api/installations/session', data=json.dumps(payload).encode(),
                                  headers={'Content-Type': 'application/json', 'Origin': origin})
                if expected == 200:
                    with urlopen(request) as response:
                        self.assertEqual(json.load(response)['status'], 'draft')
                else:
                    with self.assertRaises(HTTPError) as error:
                        urlopen(request)
                    self.assertEqual(error.exception.code, expected)
            with urlopen(base+'/api/installations/session') as response:
                self.assertEqual(len(json.load(response)), 1)
            self.assertEqual((directory/'session.json').read_text(), original)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
