import hashlib
import json
import tempfile
import threading
import urllib.request
import urllib.error
import unittest
from pathlib import Path
from unittest.mock import patch

import annotations
from perception import signature, write_json


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root/'session').mkdir()
        (self.root/'session/camera.mp4').write_bytes(b'test')
        (self.root/'session/session.json').write_text('{}')
        folder = self.root/annotations.DATASETS[annotations.DEFAULT]
        folder.mkdir(parents=True)
        (folder/'day-01.png').write_bytes(b'image')
        write_json(folder/'annotations.json', {'samples': [{'id': 'day-01', 'sessionId': 'session',
                   'sourceSignature': signature(self.root/'session'),
                   'imageSha256': hashlib.sha256(b'image').hexdigest(), 'objects': [], 'status': 'pending'}]})
        self.payload = {'id': 'day-01', 'revision': 0, 'objects': [{'classId': 2, 'box': [.1,.1,.2,.2]}],
                        'confirmed': True, 'reviewer': 'test'}

    def tearDown(self):
        self.temp.cleanup()

    def test_save_revision_and_history(self):
        result = annotations.save(self.root, 'session', self.payload)
        self.assertEqual(result['revision'], 1)
        self.assertTrue(result['exhaustive'])
        self.assertEqual(result['history'][0]['objects'], [])
        with self.assertRaises(ValueError):
            annotations.save(self.root, 'session', self.payload)

    def test_reject_bad_box_and_missing_reviewer(self):
        for change in ({'objects': [{'classId': 2, 'box': [1,0,0,1]}]}, {'reviewer': ''}):
            with self.assertRaises(ValueError):
                annotations.save(self.root, 'session', dict(self.payload, **change))
        self.assertEqual(annotations.read(self.root)['samples'][0]['status'], 'pending')

    def test_asset_integrity_and_unknown(self):
        self.assertTrue(annotations.asset(self.root, 'day-01').is_file())
        with self.assertRaises(ValueError):
            annotations.asset(self.root, '../anything')
        (self.root/annotations.DATASETS[annotations.DEFAULT]/'day-01.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            annotations.save(self.root, 'session', self.payload)

    def test_second_dataset_and_unknown_set(self):
        from server import make_server
        folder = self.root/annotations.DATASETS['phone-v1']
        folder.mkdir(parents=True)
        (folder/'p-01.png').write_bytes(b'image')
        write_json(folder/'annotations.json', {'samples': [{
            'id': 'p-01', 'sessionId': 'session',
            'sourceSignature': signature(self.root/'session'),
            'imageSha256': hashlib.sha256(b'image').hexdigest(), 'objects': [], 'status': 'pending'}]})
        server = make_server(self.root, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base+'/api/annotations') as response:
                self.assertEqual(json.load(response)['samples'][0]['id'], 'day-01')
            with urllib.request.urlopen(base+'/api/annotations?set=phone-v1') as response:
                self.assertEqual(json.load(response)['samples'][0]['id'], 'p-01')
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(base+'/api/annotations?set=unknown')
            self.assertEqual(error.exception.code, 422)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_http_save_and_origin(self):
        from server import make_server
        server = make_server(self.root, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base+'/api/annotations') as response:
                self.assertEqual(len(json.load(response)['samples']), 1)
            req = urllib.request.Request(base+'/api/annotations/session',
                data=json.dumps(self.payload).encode(), headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req) as response:
                self.assertEqual(json.load(response)['revision'], 1)
            req.add_header('Origin', 'http://untrusted.example')
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(req)
            self.assertEqual(error.exception.code, 403)
            # Some local browsers send an Origin without the port; same host must still save.
            local = dict(self.payload, revision=1)
            req = urllib.request.Request(base+'/api/annotations/session',
                data=json.dumps(local).encode(),
                headers={'Content-Type': 'application/json', 'Origin': 'http://127.0.0.1'})
            with urllib.request.urlopen(req) as response:
                self.assertEqual(json.load(response)['revision'], 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
