import base64
import io
import json
import tempfile
import unittest
import threading
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import calibration
import materials
from server import make_server

try:
    import cv2
    import numpy as np
    from PIL import Image
    AVAILABLE = True
except ImportError:
    AVAILABLE = False


@unittest.skipUnless(AVAILABLE, 'Calibration dependencies are optional; use .venv')
class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.revision = calibration.save(self.root, 'session',
            {'vehicleId': 'lynkco_03', 'mountLabel': 'synthetic-test'},
            {'profile': None, 'hasVideo': False, 'duration': 0})
        stream = io.BytesIO()
        Image.new('RGB', (640, 480), 'white').save(stream, format='PNG')
        self.payload = {'revisionId': self.revision['id'], 'kind': 'mount', 'name': '../test.png',
                        'base64': base64.b64encode(stream.getvalue()).decode()}

    def test_upload_decode_dedup_and_provenance(self):
        result = materials.upload(self.root, 'session', self.payload)
        self.assertEqual((result['width'], result['height']), (640, 480))
        self.assertNotIn('/', result['file'])
        self.assertEqual(materials.listing(self.root, 'session')['images'][0]['revisionId'], self.revision['id'])
        with self.assertRaises(ValueError):
            materials.upload(self.root, 'session', self.payload)
        for key, value in [('base64', 'bad!'), ('revisionId', 'nonexistent'), ('kind', 'executable')]:
            with self.assertRaises(ValueError):
                materials.upload(self.root, 'session', dict(self.payload, **{key: value}))

    def test_material_shortage_blocks_solver(self):
        with self.assertRaises(ValueError):
            materials.start_solve(self.root, 'session', {'revisionId': self.revision['id'],
                'columns': 9, 'rows': 6, 'squareMm': 25, 'cameraLabel': 'synthetic', 'pipelineConfirmed': True})

    def test_http_upload_and_preview(self):
        folder = self.root / 'session'
        folder.mkdir()
        (folder / 'session.json').write_text(json.dumps({'startedElapsedNs': 1, 'startedWallMs': 1}))
        server = make_server(self.root, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            request = Request(base+'/api/materials/session', data=json.dumps(self.payload).encode(),
                              headers={'Content-Type': 'application/json', 'Origin': base})
            with urlopen(request) as response:
                record = json.load(response)
            with urlopen(base+'/media/session/'+record['file']) as response:
                self.assertEqual(response.headers['Content-Type'], 'image/png')
                self.assertTrue(response.read().startswith(b'\x89PNG'))
            with urlopen(base+'/api/materials/session') as response:
                self.assertEqual(len(json.load(response)['images']), 1)
            with self.assertRaises(HTTPError) as error:
                urlopen(base+'/media/session/%2e%2e%2fsession.json')
            self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_synthetic_intrinsics_and_holdout(self):
        matrix = np.array([[900., 0., 640.], [0., 905., 360.], [0., 0., 1.]])
        board = np.zeros((54, 3), np.float32)
        board[:, :2] = np.mgrid[0:9, 0:6].T.reshape(-1, 2) * .025
        points = []
        for i in range(20):
            rotation = np.array([-.4 + (i % 5) * .18, -.35 + (i % 4) * .22, -.1 + (i % 3) * .08])
            translation = np.array([-.25 + (i % 4) * .09, -.17 + (i // 4) * .055, .6 + (i % 3) * .1])
            projected, _ = cv2.projectPoints(board, rotation, translation, matrix, np.zeros(5))
            points.append(projected)
        result = materials.solve_points(points, (1280, 720), 9, 6, 25)
        self.assertLess(result['rmsPx'], .01)
        self.assertAlmostEqual(result['cameraMatrix'][0][0], 900., delta=1)
        self.assertLess(max(result['holdoutErrorsPx']), .01)
        self.assertEqual(result['calibrationStatus'], 'uncalibrated')
        self.assertFalse(set(result['trainingIndices']) & set(result['holdoutIndices']))
        self.assertEqual(len(result['holdoutIndices']), 4)

    def test_rendered_checkerboard_detection(self):
        image = np.full((720, 1280), 255, np.uint8)
        for y in range(7):
            for x in range(10):
                if (x + y) % 2 == 0:
                    image[120+y*60:120+(y+1)*60, 300+x*60:300+(x+1)*60] = 0
        found, corners = cv2.findChessboardCornersSB(image, (9, 6), cv2.CALIB_CB_NORMALIZE_IMAGE)
        self.assertTrue(found)
        self.assertEqual(corners.shape, (54, 1, 2))

    def test_video_board_extraction(self):
        from extract_boards import extract
        folder = self.root / 'session'
        folder.mkdir()
        image = np.full((480, 640, 3), 255, np.uint8)
        for y in range(7):
            for x in range(10):
                if (x + y) % 2 == 0:
                    image[100+y*35:100+(y+1)*35, 120+x*35:120+(x+1)*35] = 0
        writer = cv2.VideoWriter(str(folder / 'camera.mp4'), cv2.VideoWriter_fourcc(*'mp4v'), 10, (640, 480))
        self.assertTrue(writer.isOpened())
        for _ in range(12):
            writer.write(image)
        writer.release()
        report = extract(folder, self.revision['id'], every=.5, maximum=12)
        self.assertGreaterEqual(report['saved'], 1)
        self.assertTrue(all(r['kind'] == 'board' for r in materials.listing(self.root, 'session')['images']))

    def test_no_checkerboards_never_produces_candidate(self):
        images = []
        for i in range(12):
            stream = io.BytesIO()
            Image.new('RGB', (640, 480), (i*10, 128, 128)).save(stream, format='PNG')
            images.append(materials.upload(self.root, 'session', dict(self.payload, kind='board',
                base64=base64.b64encode(stream.getvalue()).decode())))
        job = {'id': 'synthetic-run', 'board': {'columns': 9, 'rows': 6, 'squareMm': 25}}
        materials.run_solve(self.root, 'session', job, images)
        result = json.loads((materials.directory(self.root, 'session')/'runs/synthetic-run.json').read_text(encoding='utf-8'))
        self.assertEqual(result['status'], 'needs_more_data')
        self.assertEqual(result['acceptedImages'], [])
        self.assertEqual(len(result['rejectedImages']), 12)


if __name__ == '__main__':
    unittest.main()
