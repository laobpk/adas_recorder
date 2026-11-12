import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import av
import numpy as np
import perception
import reviews
from server import make_server


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.folder=self.root/'session'
        self.folder.mkdir()
        (self.folder/'session.json').write_text('{}')
        with av.open(str(self.folder/'camera.mp4'),'w') as container:
            stream=container.add_stream('libx264',rate=10)
            stream.width,stream.height,stream.pix_fmt=64,48,'yuv420p'
            for i in range(20):
                frame=av.VideoFrame.from_ndarray(np.full((48,64,3),i*10,np.uint8),format='rgb24')
                for packet in stream.encode(frame):container.mux(packet)
            for packet in stream.encode():container.mux(packet)
        self.payload={'id':str(uuid.uuid4()),'time':.56,'kinds':['blur'],'notes':'test'}

    def test_capture_update_idempotency_and_stale_source(self):
        original=(self.folder/'camera.mp4').read_bytes()
        record=reviews.save(self.root,'session',self.payload)
        self.assertAlmostEqual(record['frameTime'],.5)
        self.assertEqual(record['imageSize'],[64,48])
        self.assertEqual(record['revision'],1)
        self.assertIsNone(record['prediction'])
        self.assertEqual(reviews.save(self.root,'session',self.payload),record)
        self.assertEqual(len(reviews.listing(self.root,'session')),1)
        image=reviews.directory(self.root,'session')/(record['id']+'.png')
        from PIL import Image
        with Image.open(image) as picture:self.assertEqual(picture.size,(64,48))
        updated=reviews.save(self.root,'session',dict(self.payload,action='update',revision=1,state='confirmed',notes='checked'))
        self.assertEqual(updated['history'][0]['notes'],'test')
        self.assertEqual(updated['revision'],2)
        with self.assertRaises(ValueError):reviews.save(self.root,'session',dict(self.payload,action='update',revision=1))
        self.assertEqual((self.folder/'camera.mp4').read_bytes(),original)
        self.assertFalse(reviews.listing(self.root,'session')[0]['sourceChanged'])
        (self.folder/'session.json').write_text('{"changed":true}')
        self.assertTrue(reviews.listing(self.root,'session')[0]['sourceChanged'])

    def test_reject_invalid(self):
        for change in ({'time':True},{'time':float('nan')},{'time':-1},{'time':20},{'kinds':[]},
                       {'kinds':['invalid']},{'notes':'x'*2001},{'state':'bad'},{'id':'../escape'},
                       {'runId':str(uuid.uuid4())}):
            with self.subTest(change=change):
                with self.assertRaises((ValueError,OSError)):reviews.save(self.root,'session',dict(self.payload,**change))
        self.assertEqual(reviews.listing(self.root,'session'),[])

    def test_end_frame_and_session_isolation(self):
        record=reviews.save(self.root,'session',dict(self.payload,time=2))
        self.assertAlmostEqual(record['frameTime'],1.9)
        with self.assertRaises(ValueError):
            reviews.save(self.root,'other',dict(self.payload,action='update',revision=1))

    def test_prediction_snapshot(self):
        run=str(uuid.uuid4())
        result={'sourceSignature':perception.signature(self.folder),'params':{'start':0,'seconds':1,'fps':5},
                'model':'fixture','modelSha256':{},'frames':[{'time':.5,'objects':[],'lanes':[]}]}
        path=perception.output_dir(self.root,'session')/(run+'.json')
        perception.write_json(path,result)
        record=reviews.save(self.root,'session',dict(self.payload,runId=run))
        self.assertEqual(record['prediction']['frame']['time'],.5)
        other=reviews.save(self.root,'session',dict(self.payload,id=str(uuid.uuid4()),time=1.2,runId=run))
        self.assertIsNone(other['prediction']['frame'])

    def test_http_guards_images_and_export(self):
        server=make_server(self.root,0)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def post(payload,origin=None):
            headers={'Content-Type':'application/json'}
            if origin:headers['Origin']=origin
            return urlopen(Request(base+'/api/reviews/session',data=json.dumps(payload).encode(),headers=headers))
        try:
            with post(self.payload) as response:record=json.load(response)
            with urlopen(base+'/api/reviews/session') as response:self.assertEqual(len(json.load(response)),1)
            with urlopen(base+'/review-image/session/'+record['id']+'.png') as response:
                self.assertEqual(response.headers['Content-Type'],'image/png')
                self.assertTrue(response.read().startswith(b'\x89PNG'))
            with self.assertRaises(HTTPError) as error:post(self.payload,'http://evil.invalid')
            self.assertEqual(error.exception.code,403)
            with self.assertRaises(HTTPError):urlopen(base+'/review-image/session/%2e%2e%2fsecret.png')
            with self.assertRaises(HTTPError):post(dict(self.payload,kinds=[]))
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':unittest.main()
