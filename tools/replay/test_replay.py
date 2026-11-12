import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import byte_range, envelope, load_session, make_server


class ReplayTests(unittest.TestCase):
    def test_lan_binding_and_host_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            server = make_server(Path(temp), 0, '0.0.0.0')
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                self.assertEqual(server.server_address[0], '0.0.0.0')
                with urlopen(base + '/checkerboard.html') as response:
                    self.assertEqual(response.status, 200)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(base + '/api/sessions', headers={'Host': 'untrusted.example'}))
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_ranges(self):
        self.assertEqual(byte_range(None, 100), (0, 99, False))
        self.assertEqual(byte_range('bytes=10-20', 100), (10, 20, True))
        self.assertEqual(byte_range('bytes=90-', 100), (90, 99, True))
        self.assertEqual(byte_range('bytes=-20', 100), (80, 99, True))
        for value in ['bytes=100-', 'bytes=30-20', 'bytes=-0', 'bytes=0-2,5-8']:
            with self.assertRaises(ValueError):
                byte_range(value, 100)

    def test_extrema_and_gaps(self):
        points = [[i / 50, 0, 1, 2] for i in range(10000)]
        points[555][2] = 999
        points = points[:5000] + points[6000:]
        result = envelope(points)
        self.assertIn(points[555], result)
        self.assertIn(points[4999], result)
        self.assertIn(points[5000], result)
        self.assertTrue(any(p[1] is None for p in result))
        self.assertLess(len(result), 3000)

    def test_gps_only_and_http(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'test'
            folder.mkdir()
            origin = 987654321098765
            (folder / 'session.json').write_text(json.dumps({
                'startedElapsedNs': origin, 'startedWallMs': 100000,
                'events': [{'elapsedNs': origin + 10_000_000_000, 'type': 'stop'}]}))
            (folder / 'gps.csv').write_text('elapsed_ns,location_elapsed_ns,lat,lon,speed_mps,accuracy_m\n'
                                          f'{origin+1000000000},{origin+1000000000},32,119,NaN,4\n')
            data = load_session(folder)
            self.assertFalse(data['hasVideo'])
            self.assertIsNone(data['profile'])
            self.assertEqual(data['gps'][0], [1., 32., 119., None, 4.])
            self.assertEqual(data['duration'], 10)
            json.dumps(data, allow_nan=False)
            (folder / 'camera.mp4').write_bytes(bytes(range(100)))
            server = make_server(root, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(Request(base+'/video/test', headers={'Range': 'bytes=10-19'})) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers['Content-Range'], 'bytes 10-19/100')
                    self.assertEqual(response.read(), bytes(range(10, 20)))
                with urlopen(Request(base+'/video/test', method='HEAD')) as response:
                    self.assertEqual(response.headers['Content-Length'], '100')
                    self.assertEqual(response.read(), b'')
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(base+'/video/test', headers={'Range': 'bytes=100-'}))
                self.assertEqual(error.exception.code, 416)
                with self.assertRaises(HTTPError) as error:
                    urlopen(base+'/%2e%2e/session.json')
                self.assertEqual(error.exception.code, 404)
                with urlopen(base+'/api/sessions/test') as response:
                    self.assertEqual(json.load(response)['gps'][0][0], 1)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_nov6_real_session_http(self):
        root = Path(__file__).resolve().parents[3]
        folder = root / '20261106_073531'
        if not (folder / 'camera.mp4').is_file():
            self.skipTest('Nov 6 commute unavailable')
        data = load_session(folder)
        self.assertTrue(data['hasVideo'])
        self.assertEqual(data['frames'], 52787)
        self.assertEqual(len(data['gps']), 3499)
        json.dumps(data, allow_nan=False)
        server = make_server(root, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(base + '/api/sessions/20261106_073531', timeout=30) as response:
                actual = json.load(response)
            self.assertEqual(actual['frames'], data['frames'])
            self.assertEqual(actual['gps'], data['gps'])
            size = (folder / 'camera.mp4').stat().st_size
            for start in (0, size // 2, size - 32):
                with (folder / 'camera.mp4').open('rb') as source:
                    source.seek(start)
                    expected = source.read(32)
                request = Request(base + '/video/20261106_073531', headers={'Range': f'bytes={start}-{start+31}'})
                with urlopen(request, timeout=10) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers['Content-Range'], f'bytes {start}-{start+31}/{size}')
                    self.assertEqual(response.read(), expected)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_commute_report_route(self):
        with tempfile.TemporaryDirectory() as temp:
            server=make_server(Path(temp),0)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(base+'/commute-review/') as response:
                    self.assertIn('通勤'.encode(),response.read())
                for suffix in ('%2e%2e/HANDOVER.md','lane-review%5c..%5c..%5cHANDOVER.md','C:/Windows/win.ini','check-review.cjs'):
                    with self.assertRaises(HTTPError) as error:urlopen(base+'/commute-review/'+suffix)
                    self.assertEqual(error.exception.code,404)
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_real_sessions(self):
        root = Path(__file__).resolve().parents[3]
        if not (root / '20261012_074045').is_dir():
            self.skipTest('Local road-test recordings unavailable')
        latest = load_session(root / '20261012_074045')
        self.assertEqual(latest['frames'], 33776)
        self.assertEqual(len(latest['gps']), 2252)
        self.assertFalse(any(g['type'] == '相机回调间隔' and g['seconds'] > 1 for g in latest['gaps']))
        old = load_session(root / '20261005_102835')
        longest = max(g['seconds'] for g in old['gaps'] if g['type'] == '相机回调间隔')
        self.assertAlmostEqual(longest, 44.45169130199997)
        self.assertAlmostEqual(old['gps'][-1][0], 607.80794036)


if __name__ == '__main__':
    unittest.main()
