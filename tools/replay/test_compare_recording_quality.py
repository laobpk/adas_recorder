import copy
import unittest
from compare_recording_quality import compare


def report():
 return dict(schemaVersion=1,sessionId='fixture',durationSeconds=60,
  health=dict(batteryTemperatureC={'max':40},chargingStates={'true':60}),
  phone=dict(pipelineMs={'median':500},configuredIntervalMs=1000),stop=dict(totalMs=None),
  video=dict(status='decoded',pts=dict(first=0,last=60,gaps=[{},{}],intervalSeconds={'max':.6})))


class CompareTests(unittest.TestCase):
 def test_normalizes_duration_not_raw_gap_count(self):
  a=report();b=copy.deepcopy(a);b['video']['pts']['last']=120;b['durationSeconds']=120
  r=compare(a,b);rows={v['metric']:v for v in r['rows']}
  self.assertEqual(rows['videoGapsPerMinute']['before'],2);self.assertEqual(rows['videoGapsPerMinute']['after'],1)
  self.assertIn('sessionSeconds: differs',r['conditions']);self.assertIsNone(rows['stopSaveMs']['difference'])
 def test_failed_decode_does_not_claim_zero_gaps(self):
  a=report();b=copy.deepcopy(a);b['video']['status']='decode_error'
  r=compare(a,b);rows={v['metric']:v for v in r['rows']}
  self.assertIsNone(rows['videoGapsPerMinute']['after']);self.assertIsNone(rows['maxVideoGapSeconds']['difference'])
 def test_unknown_cadence_and_input_preservation(self):
  a=report();a['phone'].pop('configuredIntervalMs');before=copy.deepcopy(a)
  r=compare(a,a);self.assertIn('analysisIntervalMs: unknown',r['conditions']);self.assertEqual(a,before)


if __name__=='__main__':unittest.main()
