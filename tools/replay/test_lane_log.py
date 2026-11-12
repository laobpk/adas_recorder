import json
import tempfile
import unittest
from pathlib import Path

import lane_log


def record(rows):
    return {'vehicleBoxes': [], 'laneRows': rows}


class LaneLogTests(unittest.TestCase):
    def test_accepts_empty_and_non_empty(self):
        self.assertTrue(lane_log.parse(record([]))['empty'])
        parsed = lane_log.parse(record([{'y': 0.62, 'runs': [[0.3, 0.33], [0.7, 0.72]]}]))
        self.assertFalse(parsed['empty'])
        self.assertEqual(parsed['runs'], 2)

    def test_accepts_fifteen_rows(self):
        rows = [{'y': round(0.50 + 0.03 * i, 3), 'runs': [[0.2, 0.22]]} for i in range(15)]
        parsed = lane_log.parse(record(rows))
        self.assertEqual(len(parsed['rows']), 15)

    def test_rejects_bad_values(self):
        for rows in ([{'y': 1.2, 'runs': []}],
                     [{'y': 0.6, 'runs': [[0.5, 0.4]]}],
                     [{'y': 0.6, 'runs': [[0.1, 1.2]]}],
                     [{'y': '0.6', 'runs': []}],
                     [{'y': 0.6, 'runs': 'x'}]):
            with self.assertRaises(ValueError):
                lane_log.parse(record(rows))

    def test_missing_field_is_reported_not_crashing(self):
        parsed = lane_log.parse({'vehicleBoxes': []})
        self.assertFalse(parsed['present'])
        self.assertTrue(parsed['empty'])

    def test_invalid_topology_and_null(self):
        for rows in (None, [{'y': .6, 'runs': []}, {'y': .6, 'runs': []}],
                     [{'y': .7, 'runs': []}, {'y': .6, 'runs': []}],
                     [{'y': .6, 'runs': [[.1,.3],[.2,.4]]}],
                     [{'y': .6, 'runs': [[.4,.5],[.1,.2]]}]):
            with self.assertRaises(ValueError): lane_log.parse(record(rows))

    def test_summary_distinguishes_missing_empty_invalid_and_continues(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            data=[{'vehicleBoxes': []}, record([]), record(None),
                  record([{'y': .6,'runs': [[.2,.3]]}])]
            (folder/'perception.jsonl').write_text('\n'.join(map(json.dumps,data)),encoding='utf-8')
            result=lane_log.summarize(folder)
            self.assertEqual(result['records'],4)
            for key in ('recordsMissingLaneRows','recordsWithEmptyLaneRows','invalidLaneRecords','recordsWithLaneRuns'):
                self.assertEqual(result[key],1)
            self.assertEqual(result['issues'][0]['line'],3)

    def test_summarize_counts(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            lines = [json.dumps(record([])), json.dumps(record([{'y': 0.62, 'runs': [[0.1, 0.2]]}])), 'not json']
            (folder / 'perception.jsonl').write_text('\n'.join(lines), encoding='utf-8')
            summary = lane_log.summarize(folder)
            self.assertEqual(summary['records'], 2)
            self.assertEqual(summary['recordsWithLaneRuns'], 1)
            self.assertEqual(summary['invalidLines'], 1)


if __name__ == '__main__':
    unittest.main()
