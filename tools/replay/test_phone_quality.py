import json
import tempfile
import unittest
from pathlib import Path
from phone_quality import summarize

class PhoneQualityTest(unittest.TestCase):
    def test_fast_setting_is_not_observed_frequency(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'perception-config.json').write_text(json.dumps(dict(analysisIntervalMs=500,samplingPolicy='minimum_start_to_start_no_backlog')),encoding='utf-8')
            rows=[dict(sensorTimestampNs=t,receivedNs=t+1,completedNs=t+600_000_000,vehicleCandidates=0) for t in [1_000_000_000,1_800_000_000,2_600_000_000]]
            (p/'perception.jsonl').write_text('\n'.join(json.dumps(x) for x in rows),encoding='utf-8')
            r=summarize(p,1_000_000_000,4)
            self.assertEqual(r['configuredIntervalMs'],500)
            self.assertAlmostEqual(r['observedCompletionHz'],1.25)
    def test_configured_cadence_without_inference_log(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);config=p/'perception-config.json'
            config.write_text(json.dumps(dict(analysisIntervalMs=3000,samplingPolicy='minimum_start_to_start_no_backlog')),encoding='utf-8')
            r=summarize(p,1,10);self.assertEqual(r['configuredIntervalMs'],3000)
            self.assertFalse(r['present']);self.assertEqual(r['thresholdSeconds'],2.5)
            config.write_text('{broken',encoding='utf-8')
            r=summarize(p,1,10);self.assertTrue(r['invalidConfiguration']);self.assertIsNone(r['configuredIntervalMs'])

    def test_box_coordinates_and_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            base=dict(sensorTimestampNs=1_000_000_000,receivedNs=1_100_000_000,completedNs=1_500_000_000,vehicleCandidates=1)
            box=dict(schemaVersion=2,coordinateSpace='camera_yuv_unrotated',imageWidth=640,imageHeight=360,vehicleBoxes=[[10,20,100,200,.75]])
            for extra,expected in [(box,True),({},False),({**box,'vehicleBoxes':[[0,0,700,200,.5]]},False),({**box,'coordinateSpace':'unknown'},False)]:
                (p/'perception.jsonl').write_text(json.dumps({**base,**extra}),encoding='utf-8')
                result=summarize(p,1_000_000_000,3)
                self.assertEqual('boxes' in result['frames'][0],expected)
                self.assertEqual(result['invalidBoxes'],int(bool(extra) and not expected))

    def test_missing_is_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(summarize(Path(d), 1, 10)['present'])

    def test_invalid_errors_and_edges(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            def row(t):
                return dict(sensorTimestampNs=t*1_000_000_000, receivedNs=t*1_000_000_000+100_000_000,completedNs=t*1_000_000_000+500_000_000,vehicleCandidates=0)
            lines=[json.dumps(row(4)), '{broken', json.dumps({'error':'failed'}),json.dumps(row(3)),json.dumps(row(8))]
            (p/'perception.jsonl').write_text('\n'.join(lines),encoding='utf-8')
            r=summarize(p,1_000_000_000,12)
            self.assertEqual((len(r['frames']),r['errors'],r['invalid']),(2,1,2))
            self.assertEqual(len(r['gaps']),3)
            self.assertAlmostEqual(r['pipelineMedianMs'],400)
            self.assertEqual(r['frames'][0]['vehicles'],0)

if __name__=='__main__':unittest.main()
