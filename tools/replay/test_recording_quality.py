import json
import tempfile
import unittest
from pathlib import Path

from recording_quality import audit, cached, markdown, stop_summary, timeline, camera_settings


class RecordingQualityTests(unittest.TestCase):
    def test_actual_camera_ev_and_missing_values(self):
        r=camera_settings([dict(focus_distance='0.05',ae_compensation_steps='-12',ae_compensation_step_ev='0.1'),dict(focus_distance='NaN')])
        self.assertEqual(r['fields']['actualEv'],dict(values=[-1.2],missing=1))
        self.assertEqual(r['fields']['focus_distance'],dict(values=[.05],missing=1))
    def test_cached_report_rejects_changed_or_added_sources(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/'test';folder.mkdir()
            (folder/'session.json').write_text(json.dumps(dict(id='test',startedElapsedNs=1_000_000_000)),encoding='utf-8')
            self.assertEqual(cached(root,'test')['status'],'not_generated')
            report=audit(folder)
            dest=root/'.adas-analysis'/'quality';dest.mkdir(parents=True)
            (dest/'test.json').write_text(json.dumps(report),encoding='utf-8')
            self.assertEqual(cached(root,'test')['status'],'ready')
            (folder/'health.csv').write_text('elapsed_ns\n',encoding='utf-8')
            self.assertEqual(cached(root,'test')['status'],'stale')
            (folder/'health.csv').unlink()
            (folder/'session.json').write_text('{}',encoding='utf-8')
            self.assertEqual(cached(root,'test')['status'],'stale')

    def test_missing_data_is_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/'session.json').write_text(json.dumps(dict(id='empty', startedElapsedNs=1_000_000_000)), encoding='utf-8')
            r = audit(folder)
            self.assertEqual(r['video']['status'], 'missing')
            self.assertFalse(r['phone']['present'])
            self.assertIsNone(r['stop']['totalMs'])
            self.assertIsNone(r['health']['batteryTemperatureC'])
            self.assertIn('未知', markdown(r))

    def test_stop_uses_intent_time_not_worker_write_time(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'stop_trace.jsonl'
            rows = [(2_000_000_000, 'stop_intent_received_ns=1000000000'),
                    (2_100_000_000, 'session_save_begin'), (2_200_000_000, 'session_save_end')]
            p.write_text('\n'.join(json.dumps(dict(elapsedNs=t, phase=s)) for t,s in rows), encoding='utf-8')
            r = stop_summary(p)
            self.assertEqual(r['totalMs'], 1200)
            self.assertEqual(r['stages'][0]['ms'], 100)
            p.write_text(json.dumps(dict(elapsedNs=2_000_000_000, phase='stop_intent_received_ns=1000000000')), encoding='utf-8')
            self.assertIsNone(stop_summary(p)['totalMs'])

    def test_corrupt_stop_and_timestamp_order_are_exposed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'stop_trace.jsonl'
            p.write_text('{broken\n'+json.dumps(dict(elapsedNs=5,phase='session_save_end')), encoding='utf-8')
            r = stop_summary(p)
            self.assertEqual(r['invalid'], 2)
            self.assertIsNone(r['totalMs'])
        r = timeline([0, .066, .666, .666, .5])
        self.assertEqual(len(r['gaps']), 1)
        self.assertEqual(r['nonIncreasing'], 2)

    def test_real_mp4_decode_kept_separate_from_callbacks(self):
        import av
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/'session.json').write_text(json.dumps(dict(id='synthetic',startedElapsedNs=1_000_000_000)), encoding='utf-8')
            (folder/'camera_timestamps.csv').write_text('sensor_timestamp_ns\n1000000000\n1600000000\n', encoding='utf-8')
            with av.open(str(folder/'camera.mp4'), 'w') as c:
                stream = c.add_stream('mpeg4', rate=15)
                stream.width = stream.height = 64
                stream.pix_fmt = 'yuv420p'
                for _ in range(3):
                    frame = av.VideoFrame.from_ndarray(np.zeros((64,64,3),dtype=np.uint8), format='rgb24')
                    for packet in stream.encode(frame): c.mux(packet)
                for packet in stream.encode(): c.mux(packet)
            r = audit(folder, True)
            self.assertEqual(r['video']['status'], 'decoded')
            self.assertEqual(r['video']['frames'], 3)
            self.assertEqual(len(r['video']['pts']['gaps']), 0)
            self.assertEqual(len(r['cameraCallbacks']['gaps']), 1)
            self.assertTrue(all(len(s['sha256']) == 64 for s in r['sources']))


if __name__ == '__main__':
    unittest.main()
