import json,tempfile,unittest
from pathlib import Path
import cone_quality
class ConeQualityTest(unittest.TestCase):
 def evaluate(self,rows=None,config=None):
  with tempfile.TemporaryDirectory() as directory:
   p=Path(directory)
   if rows is not None:(p/'cone-candidates.jsonl').write_text('\n'.join(json.dumps(r) for r in rows),encoding='utf-8')
   if config is not None:(p/'perception-config.json').write_text(json.dumps(config),encoding='utf-8')
   return cone_quality.summarize(p,1,60)
 def row(self):return dict(schemaVersion=1,experimental=True,coordinateSpace='normalized_camera_yuv_unrotated',sensorTimestampNs=1,receivedNs=2,completedNs=3,imageWidth=640,imageHeight=360,boxes=[])
 def test_states(self):
  self.assertEqual(self.evaluate()['status'],'not_recorded');self.assertEqual(self.evaluate(config={'coneExperiment':False})['status'],'disabled');self.assertEqual(self.evaluate(config={'coneExperiment':True})['status'],'no_samples');self.assertEqual(self.evaluate([self.row()])['status'],'sampled')
 def test_empty_is_sample(self):
  result=self.evaluate([self.row()]);self.assertEqual(len(result['frames']),1);self.assertEqual(result['frames'][0]['boxes'],[])
 def test_bad_box_and_time(self):
  for key,value in [('boxes',[[0,0,float('nan'),1,.8]]),('completedNs',0),('schemaVersion',True),('imageWidth',False)]:
   row=self.row();row[key]=value;self.assertEqual(self.evaluate([row])['invalid'],1)
 def test_duplicate_and_error(self):
  result=self.evaluate([self.row(),self.row(),dict(error='missing',disabled=True)]);self.assertEqual(result['status'],'failed');self.assertEqual(result['invalid'],1);self.assertEqual(result['errors'],1)
 def test_invalid_config(self):self.assertTrue(self.evaluate(config={'coneExperiment':'false'})['invalidConfiguration'])
if __name__=='__main__':unittest.main()
