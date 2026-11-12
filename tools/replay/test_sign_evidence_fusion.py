import unittest
from sign_evidence_fusion import combine, join


def variants(*values):
    return [{'readings':[{'integerReading':v,'score':.99} for v in values]}]


class FusionTests(unittest.TestCase):
    def test_digits_need_shape(self):
        self.assertEqual(combine({'typeCue':'unknown'},variants(0))['evidenceCue'],'unknown')

    def test_shape_without_digits_or_conflict(self):
        for vs in (variants(),variants(None),variants(60,80)):
            self.assertEqual(combine({'typeCue':'red_ring_white_center'},vs)['evidenceCue'],'unknown')

    def test_joint_evidence_not_semantics(self):
        r = combine({'typeCue':'red_ring_white_center'},variants(60))
        self.assertEqual(r['evidenceCue'],'red_ring_with_digits')
        self.assertEqual(r['objectType'],'unknown')
        self.assertIsNone(r['effectiveSpeedLimitKmh'])

    def test_alignment_and_crop(self):
        shape = dict(caseId='a',sessionId='s',time=1,imageSha256='img',cropPixels=[0,0,20,20],
                     typeCue='red_ring_white_center',assistantReview=None)
        doc = {'datasets':[{'inputSha256':'hash','rows':[shape]}]}
        row = dict(shape,variants=variants(60))
        self.assertEqual(len(join(doc,{'inputSha256':'hash','rows':[row]})),1)
        for field,value in [('time',2),('imageSha256','bad'),('cropPixels',[0,0,20,25])]:
            with self.assertRaises(ValueError):join(doc,{'inputSha256':'hash','rows':[dict(row,**{field:value})]})
        with self.assertRaises(ValueError):join(doc,{'inputSha256':'bad','rows':[row]})
        with self.assertRaises(ValueError):join(doc,{'inputSha256':'hash','rows':[row,row]})


if __name__ == '__main__':unittest.main()
