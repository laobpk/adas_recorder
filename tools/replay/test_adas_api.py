import json
import math
import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import urlopen

from server import make_server

import adas_api
import shadow_ldw as sl


def make_session(root, name):
    folder = Path(root) / name
    folder.mkdir(parents=True)
    (folder / 'camera.mp4').write_bytes(b'')
    (folder / 'camera_timestamps.csv').write_text('sensor_timestamp_ns\n1000000000\n', encoding='utf-8')
    return folder


class SessionIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name) / 'data'
        self.project = Path(self.temp.name) / 'project'
        self.data.mkdir()
        (self.project / 'calibration/sessions').mkdir(parents=True)
        self.original = (adas_api.DATA_ROOT, adas_api.PROJECT, dict(adas_api.CACHE))
        adas_api.DATA_ROOT = self.data
        adas_api.PROJECT = self.project
        adas_api.CACHE.clear()

    def tearDown(self):
        adas_api.DATA_ROOT, adas_api.PROJECT, cache = self.original
        adas_api.CACHE.clear()
        adas_api.CACHE.update(cache)

    def test_rejects_path_tricks(self):
        for name in ('..', '../x', 'a/b', 'a\\b', 'C:foo', '.hidden', '', 'unknown'):
            with self.assertRaises(ValueError):
                adas_api._session_folder(name)

    def test_each_session_reads_its_own_gps(self):
        a = make_session(self.data, '20260101_000000')
        b = make_session(self.data, '20260102_000000')
        (a / 'gps.csv').write_text('elapsed_ns,speed_mps\n1500000000,10.0\n', encoding='utf-8')
        (b / 'gps.csv').write_text('elapsed_ns,speed_mps\n1500000000,20.0\n', encoding='utf-8')
        self.assertEqual(adas_api.session_data('20260101_000000')['speeds'], [(0.5, 10.0)])
        self.assertEqual(adas_api.session_data('20260102_000000')['speeds'], [(0.5, 20.0)])

    def test_missing_calibration_is_uncalibrated_not_default(self):
        make_session(self.data, '20260103_000000')
        data = adas_api.session_data('20260103_000000')
        self.assertIsNone(data['lines'])
        self.assertEqual(data['calibration'], 'default')

    def test_session_calibration_is_used(self):
        make_session(self.data, '20260104_000000')
        (self.project / 'calibration/sessions/20260104_000000.json').write_text(
            '{"left":{"slope":-0.5,"intercept":0.7},"right":{"slope":0.5,"intercept":0.2}}', encoding='utf-8')
        data = adas_api.session_data('20260104_000000')
        self.assertEqual(data['calibration'], 'session')
        self.assertAlmostEqual(data['lines']['left']['slope'], -0.5)

    def test_cache_invalidates_when_calibration_changes(self):
        make_session(self.data, '20260105_000000')
        path = self.project / 'calibration/sessions/20260105_000000.json'
        path.write_text('{"left":{"slope":-0.5,"intercept":0.7},"right":{"slope":0.5,"intercept":0.2}}', encoding='utf-8')
        self.assertAlmostEqual(adas_api.session_data('20260105_000000')['lines']['left']['slope'], -0.5)
        path.write_text('{"left":{"slope":-0.6,"intercept":0.7},"right":{"slope":0.5,"intercept":0.2}}', encoding='utf-8')
        self.assertAlmostEqual(adas_api.session_data('20260105_000000')['lines']['left']['slope'], -0.6)

    def test_b_does_not_inherit_a_calibration(self):
        make_session(self.data, '20260106_000000')
        make_session(self.data, '20260107_000000')
        (self.project / 'calibration/sessions/20260106_000000.json').write_text(
            '{"left":{"slope":-0.5,"intercept":0.7},"right":{"slope":0.5,"intercept":0.2}}', encoding='utf-8')
        self.assertEqual(adas_api.session_data('20260106_000000')['calibration'], 'session')
        self.assertIsNone(adas_api.session_data('20260107_000000')['lines'])


    def test_server_root_and_calibration_are_isolated(self):
        name = '20261106_073531'
        a = make_session(self.data, name)
        other = self.data.parent / 'alternate'
        b = make_session(other, name)
        (b / 'session.json').write_text('{}', encoding='utf-8')
        (self.project / f'calibration/sessions/{name}.json').write_text(
            '{"left":{},"right":{}}', encoding='utf-8')
        self.assertEqual(adas_api.session_data(name)['folder'], a.resolve())
        with make_server(other, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with patch.object(adas_api, 'decode', return_value=(None, 0.0)) as decode, \
                        patch.object(adas_api, 'engine', return_value=Mock(infer_objects=Mock(return_value=[]))), \
                        patch.object(adas_api, '_cone_state', return_value=([], 'valid_empty', {}, None)):
                    with urlopen(base + f'/api/adas/frame?session={name}&time=0', timeout=10) as response:
                        result = json.load(response)
                decode.assert_called_once_with(b.resolve(), 0.0)
                self.assertEqual(result['ldw']['left']['reason'], 'calibration_unavailable')
            finally:
                server.shutdown()
                thread.join()

    def test_current_ldw_uses_gps_at_lane_source_time(self):
        name = '20260108_000000'
        folder = make_session(self.data, name)
        (folder / 'gps.csv').write_text(
            'elapsed_ns,location_elapsed_ns,speed_mps\n'
            '1900000000,1850000000,10\n2400000000,2400000000,0\n', encoding='utf-8')
        (folder / 'perception.jsonl').write_text(
            '{"sensorTimestampNs":2000000000,"vehicleBoxes":[],"laneRows":[]}', encoding='utf-8')
        (self.project / f'calibration/sessions/{name}.json').write_text(
            '{"left":{},"right":{}}', encoding='utf-8')
        with patch.object(adas_api, 'decode', return_value=(None, 1.5)), \
                patch.object(adas_api, 'engine', return_value=Mock(infer_objects=Mock(return_value=[]))), \
                patch.object(adas_api, '_cone_state', return_value=([], 'valid_empty', {}, None)), \
                patch.object(adas_api, 'ldw_sides', return_value={}) as evaluate:
            result = adas_api.frame(name, 1.5)
        self.assertEqual(evaluate.call_args.args[3], 10)
        self.assertEqual(result['gps']['value'], 0)
        self.assertEqual(result['ldwSource']['lanes']['gps']['fixTime'], 0.85)


class LanePairTests(unittest.TestCase):
    def test_two_records_in_range(self):
        self.assertEqual(adas_api.lane_pair([100.0, 101.0, 102.0], 102.1), (2, 1))

    def test_does_not_skip_adjacent_observations(self):
        self.assertEqual(adas_api.lane_pair([0.0, 0.9, 1.0], 1.0), (2, None))
        self.assertEqual(adas_api.lane_pair([0.0, 0.5, 1.0], 1.0), (2, 1))

    def test_single_record_has_no_previous(self):
        self.assertEqual(adas_api.lane_pair([100.0], 100.2), (0, None))

    def test_large_gap_is_not_bridged(self):
        self.assertEqual(adas_api.lane_pair([100.0, 105.0], 105.1), (1, None))

    def test_stale_current_is_rejected(self):
        self.assertEqual(adas_api.lane_pair([100.0], 103.0), (None, None))

    def test_future_records_are_ignored(self):
        self.assertEqual(adas_api.lane_pair([100.0, 200.0], 100.1), (0, None))

    def test_small_clock_offset_is_tolerated(self):
        self.assertEqual(adas_api.lane_pair([100.0, 100.02], 100.0), (1, None))


class SpeedSampleTests(unittest.TestCase):
    def test_uses_past_sample_only(self):
        sample, error = adas_api.speed_sample([0.0, 2.0], [5.0, 9.0], 1.0)
        self.assertIsNone(error)
        self.assertEqual(sample['value'], 5.0)
        self.assertEqual(sample['age'], 1.0)

    def test_future_sample_is_ignored(self):
        sample, error = adas_api.speed_sample([2.0], [9.0], 1.0)
        self.assertIsNone(sample)
        self.assertEqual(error['reason'], 'no_sample_before')

    def test_stale_sample_is_rejected(self):
        sample, error = adas_api.speed_sample([0.0], [5.0], 10.0)
        self.assertIsNone(sample)
        self.assertEqual(error['reason'], 'stale')

    def test_fresh_arrival_cannot_refresh_old_fix(self):
        sample, error = adas_api.speed_sample([10.0], [5.0], 10.5, fix_times=[6.9])
        self.assertIsNone(sample)
        self.assertEqual(error['reason'], 'stale')

    def test_invalid_values_are_rejected(self):
        for value in (float('nan'), -1.0, float('inf')):
            sample, error = adas_api.speed_sample([0.0], [value], 1.0)
            self.assertIsNone(sample)
            self.assertEqual(error['reason'], 'invalid_value')


class SustainedTests(unittest.TestCase):
    def setUp(self):
        self.original = sl.side_state

    def tearDown(self):
        sl.side_state = self.original

    def fake(self, status):
        return lambda rows, side, boundary, speed=None: {
            'status': rows.get('status', 'unknown'), 'distancePx': -60 if rows.get('status') == 'crossed' else 10,
            'reason': 'ok'}

    def test_two_different_records_are_required(self):
        sl.side_state = self.fake(None)
        lines = {'left': {'slope': -0.5, 'intercept': 0.7}, 'right': {'slope': 0.5, 'intercept': 0.2}}
        both = adas_api.ldw_sides({'status': 'crossed'}, {'status': 'crossed'}, lines, 10.0, 10.0)
        self.assertTrue(both['left']['crossedSustained'])
        only_current = adas_api.ldw_sides({'status': 'crossed'}, {'status': 'near'}, lines, 10.0, 10.0)
        self.assertFalse(only_current['left']['crossedSustained'])
        no_previous = adas_api.ldw_sides({'status': 'crossed'}, None, lines, 10.0, None)
        self.assertFalse(no_previous['left']['crossedSustained'])


class ConeStateTests(unittest.TestCase):
    def setUp(self):
        self.original = adas_api.cone_detector

    def tearDown(self):
        adas_api.cone_detector = self.original

    def test_valid_empty_is_not_error(self):
        adas_api.cone_detector = lambda: type('D', (), {'infer': lambda self, rgb, t: []})()
        cones, status, source, error = adas_api._cone_state({'cones': []}, None, 1.0)
        self.assertEqual(cones, [])
        self.assertEqual(status, 'valid_empty')
        self.assertIsNone(error)

    def test_failure_without_history_is_unavailable(self):
        def boom(self, rgb, t):
            raise RuntimeError('model missing')
        adas_api.cone_detector = lambda: type('D', (), {'infer': boom})()
        cones, status, source, error = adas_api._cone_state({'cones': []}, None, 1.0)
        self.assertEqual(cones, [])
        self.assertEqual(status, 'unavailable')
        self.assertIsNotNone(error)

    def test_failure_with_history_is_labelled_history(self):
        def boom(self, rgb, t):
            raise RuntimeError('model missing')
        adas_api.cone_detector = lambda: type('D', (), {'infer': boom})()
        data = {'cones': [(0.5, [[0.1, 0.2, 0.3, 0.4, 0.8]])]}
        cones, status, source, error = adas_api._cone_state(data, None, 1.0)
        self.assertEqual(status, 'history')
        self.assertEqual(source['kind'], 'history')
        self.assertEqual(source['sourceTime'], 0.5)
        self.assertEqual(len(cones), 1)

    def test_history_empty_is_distinct(self):
        def boom(self, rgb, t):
            raise RuntimeError('model missing')
        adas_api.cone_detector = lambda: type('D', (), {'infer': boom})()
        data = {'cones': [(0.5, [])]}
        cones, status, source, error = adas_api._cone_state(data, None, 1.0)
        self.assertEqual(cones, [])
        self.assertEqual(status, 'history_empty')


class ConeSupplementTests(unittest.TestCase):
    def test_crop_coordinates_and_baseline_dedup(self):
        import numpy as np
        baseline = [{'box': [.26, .476, .32, .5528], 'score': .51}]
        model = Mock()
        model.infer.return_value = [
            {'box': [.1, .2, .2, .36], 'score': .94},
            {'box': [.5, .2, .6, .36], 'score': .82},
            {'box': [0, .3, .1, .5], 'score': .80},
        ]
        with patch.object(adas_api, 'cone_detector', return_value=model):
            result = adas_api._cone_supplement(np.zeros((500, 1000, 3), dtype=np.uint8),
                                                7.1234567, baseline, 'valid_nonempty')
        self.assertEqual(result['status'], 'observed')
        self.assertEqual(result['sourceTime'], 7.123457)
        self.assertEqual(result['boxes'], [{'box': [.5, .476, .56, .5528], 'score': .82}])
        self.assertEqual(baseline[0]['score'], .51)
        self.assertEqual(model.infer.call_args.args[0].shape, (240, 600, 3))

    def test_fallback_does_not_run_crop(self):
        with patch.object(adas_api, 'cone_detector') as model:
            result = adas_api._cone_supplement(None, 3, [], 'history')
        model.assert_not_called()
        self.assertEqual(result, {'status': 'baseline_unavailable', 'boxes': []})

    def test_crop_error_is_separate_from_full_result(self):
        baseline = [{'box': [.2, .4, .25, .5], 'score': .8}]
        with patch.object(adas_api.cone_crop, 'detect', side_effect=RuntimeError('crop error')), \
                patch.object(adas_api, 'cone_detector'):
            result = adas_api._cone_supplement(None, 3, baseline, 'valid_nonempty')
        self.assertEqual(result, {'status': 'unavailable', 'boxes': []})
        self.assertEqual(baseline, [{'box': [.2, .4, .25, .5], 'score': .8}])


if __name__ == '__main__':
    unittest.main()
