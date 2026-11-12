"""Non-decisional lamp evidence. OCR and color do not establish signal identity."""
import math
import re

def assemble(case, ocr):
    if case['id'] != ocr['id']:
        raise ValueError('Case mismatch')
    texts, scores = ocr['text'], ocr['scores']
    if len(texts) != len(scores):
        raise ValueError('OCR length mismatch')
    readings=[]
    for text, score in zip(texts,scores):
        if not isinstance(text,str) or not isinstance(score,(int,float)) or not math.isfinite(score) or not 0<=score<=1:
            raise ValueError('Invalid OCR')
        if re.fullmatch(r'[0-9]{1,3}',text.strip()) and score>=.8:
            readings.append(dict(text=text.strip(),score=score))
    return dict(id=case['id'],session=case['session'],time=case['time'],box=case['box'],
                numericReadings=readings,numericDisplaySuspect=bool(readings),
                colorModelLabel=case['modelLabel'],colorModelRawScore=case['rawScore'],
                objectType='unknown',signalState='unknown',applicability='unknown',
                reason='numeric_evidence_requires_type_review' if readings else 'lamp_identity_unverified')
