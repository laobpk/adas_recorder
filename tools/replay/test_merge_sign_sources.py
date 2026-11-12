import unittest
from merge_sign_sources import merge


def row(box=None,value=60,labels=None,reason='joint_candidate',**extra):
    return dict(sessionId='s',time=1.,box=box or [.1,.1,.2,.2],rgbSha256='same',imageSize=[1280,720],
        modelLabels=labels or ['P-127'],ocrEvidence=[{'readings':[{'integerReading':value,'score':.99}]}],
        reason=reason,**extra)


class MergeTests(unittest.TestCase):
    def test_conflict_not_overridden_by_good_crop(self):
        r=merge([row(),row(labels=['P-127','P-106b'],reason='type_conflict')])[0]
        self.assertEqual(r['reason'],'type_conflict');self.assertIsNone(r['value'])

    def test_encoding_hash_does_not_add_frame(self):
        r=merge([row(imageSha256='png-a'),row(imageSha256='png-b')])[0]
        self.assertEqual(r['sourceCount'],2);self.assertEqual(r['observedFrames'],1)

    def test_adjacent_different_signs_separate(self):
        result=merge([row(value=40),row(box=[.6,.1,.7,.2])])
        self.assertEqual(sorted(r['value'] for r in result),[40,60])

    def test_number_conflict_kept(self):
        self.assertEqual(merge([row(value=40),row()])[0]['reason'],'ocr_conflict')

    def test_overlap_chain_not_identity(self):
        rows=[row(box=[x,.1,x+.3,.4]) for x in [.1,.19,.28]]
        self.assertEqual(merge(rows)[0]['reason'],'ambiguous_overlap_chain')

    def test_pixel_mismatch_rejected(self):
        a=row();b=row();b['rgbSha256']='different'
        with self.assertRaises(ValueError):merge([a,b])

    def test_missing_evidence_not_invented_by_union(self):
        a=row(reason='no_speed_type_evidence',labels=['P-102']);b=row(reason='ocr_insufficient',value=None)
        self.assertIsNone(merge([a,b])[0]['value'])

    def test_different_times_stay_separate(self):
        a=row();b=row();b['time']=1.1
        self.assertEqual(len(merge([a,b])),2)


if __name__=='__main__':unittest.main()
