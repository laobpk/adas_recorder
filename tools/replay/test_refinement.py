import copy
import unittest
import json
import tempfile
import uuid
from pathlib import Path
import perception
import refinement
from refinement import transform, iou


def obj(cls=2, score=.8, box=None):
    return {'classId':cls,'score':score,'box':box or [.2,.4,.4,.6],'label':'fixture'}


class RefinementTests(unittest.TestCase):
    def frames(self, *objects):
        return [{'time':i*.2,'objects':items,'lanes':[[[0,0],[1,0],[1,1]]]} for i,items in enumerate(objects)]

    def test_vehicle_merge_no_mutation(self):
        frames=self.frames([obj(),obj(7,.75),obj(0,.9)])
        before=copy.deepcopy(frames)
        result=transform(frames)[0]
        self.assertEqual(frames,before)
        self.assertEqual(len(result['objects']),2)
        self.assertEqual(result['candidates'][0]['reason'],'vehicle_duplicate')
        self.assertEqual(result['objects'][1]['displayLabel'],'机动车（车型未定）')
        self.assertEqual(result['lanes'],frames[0]['lanes'])

    def test_nearby_vehicles_kept(self):
        frames=self.frames([obj(),obj(7,.7,[.35,.4,.55,.6])])
        self.assertEqual(len(transform(frames)[0]['objects']),2)

    def test_wide_bottom_candidate_not_deleted(self):
        result=transform(self.frames([obj(box=[0,.77,1,.99]),obj(0,box=[0,.77,1,.99])]))[0]
        self.assertEqual(len(result['objects']),1)
        self.assertEqual(result['objects'][0]['classId'],0)
        self.assertEqual(len(result['rawObjects']),2)
        self.assertEqual(result['candidates'][0]['reason'],'wide_bottom_vehicle')

    def test_light_evidence_and_gap(self):
        frames=self.frames([obj(9,.8)],[obj(9,.8)],[obj(9,.6)],[obj(9,.9)])
        frames[-1]['time']=3
        result=transform(frames)
        self.assertEqual([len(f['objects']) for f in result],[0,1,0,0])
        self.assertEqual(sum(len(f['rawObjects']) for f in result),4)

    def test_iou(self):
        self.assertEqual(iou([0,0,1,1],[0,0,1,1]),1)
        self.assertEqual(iou([0,0,0,0],[0,0,0,0]),0)

    def test_derived_result_preserves_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);folder=root/'session';folder.mkdir()
            (folder/'camera.mp4').write_bytes(b'fixture')
            (folder/'session.json').write_text('{}')
            identifier=str(uuid.uuid4())
            source={'id':identifier,'status':'complete','sourceSignature':perception.signature(folder),
                    'frames':self.frames([obj(9,.4)]),'params':{'fps':5}}
            path=perception.output_dir(root,'session')/(identifier+'.json')
            perception.write_json(path,source);before=path.read_bytes()
            derived=refinement.create(root,'session',{'runId':identifier})
            self.assertEqual(derived['parentRunId'],identifier)
            self.assertEqual(derived['candidateCount'],1)
            self.assertEqual(path.read_bytes(),before)
            stored=perception.read_result(root,'session',derived['id'])
            self.assertEqual(stored['frames'][0]['rawObjects'],source['frames'][0]['objects'])
            with self.assertRaises(ValueError):refinement.create(root,'session',{'runId':derived['id']})
            with self.assertRaises(ValueError):refinement.create(root,'session',{'runId':'../escape'})


if __name__=='__main__':unittest.main()
