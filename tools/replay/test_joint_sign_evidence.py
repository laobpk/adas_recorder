import unittest
import tempfile
import hashlib
from pathlib import Path
from PIL import Image
from joint_sign_evidence import combine,snapshots,aligned


def branches(full=(),context=()):
    return [{'mode':mode,'matches':[{'modelClass':c} for c in labels]}
            for mode,labels in [('full',full),('context',context)]]


def ocr(*values):
    return [{'readings':[{'integerReading':v,'score':.99} for v in values]}]


class JointTests(unittest.TestCase):
    def test_empty_branch_abstains(self):
        self.assertEqual(combine(branches(context=['P-127']),ocr(60))['value'],60)
        self.assertEqual(combine(branches(full=['P-127']),ocr(60))['value'],60)

    def test_conflicting_branch_blocks_even_with_digits(self):
        r=combine(branches(['P-102'],['P-127']),ocr(60))
        self.assertEqual(r['reason'],'type_conflict');self.assertIsNone(r['value'])

    def test_stop_text_or_ocr_conflict_blocks(self):
        for values in ((),(None,),(60,80)):
            self.assertIsNone(combine(branches(context=['P-127']),ocr(*values))['value'])

    def test_ocr_alone_not_enough(self):
        self.assertIsNone(combine(branches(),ocr(80))['value'])

    def test_two_branches_one_observation_no_future(self):
        r=combine(branches(['P-127'],['P-127']),ocr(80,80))
        base=dict(r,caseId='a',sessionId='s',time=1.,box=[.1,.1,.2,.2])
        rows=[base,dict(base,caseId='b',time=1.5)]
        timeline=snapshots(rows)
        self.assertEqual(timeline[0]['active'][0]['frames'],1)
        self.assertEqual(timeline[1]['active'][0]['frames'],2)
        self.assertIsNone(r['effectiveSpeedLimitKmh'])

    def test_unknown_interrupts_and_next_number_separate(self):
        base=dict(caseId='a',sessionId='s',time=1.,box=[.1,.1,.2,.2],value=60)
        rows=[base,dict(base,caseId='b',time=1.4,value=None),dict(base,caseId='c',time=1.7,value=40)]
        timeline=snapshots(rows)
        self.assertEqual(timeline[1]['active'],[])
        self.assertEqual(timeline[2]['active'][0]['value'],40)
        self.assertEqual(timeline[2]['active'][0]['frames'],1)

    def test_duplicate_or_missing_branch_rejected(self):
        for b in (branches()[:1],[branches()[0],branches()[0]]):
            with self.assertRaises(ValueError):combine(b,ocr(60))

    def test_alignment_rejects_missing_duplicate_or_wrong_source(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);path=base/'frame.png'
            Image.new('RGB',(20,20)).save(path)
            sha=hashlib.sha256(path.read_bytes()).hexdigest()
            frame=dict(image='frame.png',imageSha256=sha,actualTime=1.)
            case=dict(id='a',sessionId='s',time=1.,box=[0,0,1,1],frame=frame)
            item=dict(caseId='a',sessionId='s',time=1.,imageSha256=sha,cropPixels=[0,0,20,20],variants=ocr(60))
            models=[dict(b,caseId='a',sessionId='s',time=1.,imageSha256=sha,candidateBox=case['box'])
                    for b in branches(context=['P-127'])]
            self.assertEqual(aligned({'cases':[case]},models,{'rows':[item]},base)[0]['value'],60)
            for rows in ([],[item,item],[dict(item,time=2.)],[dict(item,cropPixels=[0,0,20,19])]):
                with self.assertRaises(ValueError):aligned({'cases':[case]},models,{'rows':rows},base)
            Image.new('RGB',(20,20),'white').save(path)
            with self.assertRaises(ValueError):aligned({'cases':[case]},models,{'rows':[item]},base)


if __name__=='__main__':unittest.main()
