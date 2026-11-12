"""Join appearance and OCR evidence without claiming speed-limit semantics."""
import argparse
import hashlib
import json
from pathlib import Path
from group_sign_observations import reading


def combine(shape, variants):
    value, reason = reading(variants)
    supported = shape['typeCue'] == 'red_ring_white_center' and value is not None
    return {'evidenceCue': 'red_ring_with_digits' if supported else 'unknown',
            'integerReading': value, 'readingReason': reason,
            'objectType': 'unknown', 'effectiveSpeedLimitKmh': None,
            'applicability': 'unknown'}


def join(shapes, ocr):
    matches = [d for d in shapes['datasets'] if d['inputSha256'] == ocr['inputSha256']]
    if len(matches) != 1:
        raise ValueError('Missing or ambiguous candidate input hash')
    lookup = {r['caseId']: r for r in matches[0]['rows']}
    rows, seen = [], set()
    for row in ocr['rows']:
        key = row['caseId']
        if key in seen or key not in lookup:
            raise ValueError('Duplicate or unknown observation')
        seen.add(key)
        shape = lookup[key]
        for field in ('sessionId','time','imageSha256'):
            if row[field] != shape[field]:
                raise ValueError('Mismatched OCR evidence')
        if list(row['cropPixels']) != list(shape['cropPixels']):
            raise ValueError('OCR must use the exact candidate crop')
        rows.append(dict(combine(shape,row['variants']), caseId=key,
                         sessionId=row['sessionId'],time=row['time'],
                         typeCue=shape['typeCue'],assistantReview=shape['assistantReview']))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('shapes',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('ocr',type=Path,nargs='+')
    args = p.parse_args()
    if args.output.exists(): raise ValueError('Output exists')
    raw = args.shapes.read_bytes()
    shapes = json.loads(raw)
    outputs = []
    for path in args.ocr:
        data = path.read_bytes()
        rows = join(shapes,json.loads(data))
        outputs.append({'ocr':str(path.resolve()),'ocrSha256':hashlib.sha256(data).hexdigest(),'rows':rows})
        print(json.dumps({'ocr':str(path),'count':len(rows),'supported':[
            [r['caseId'],r['integerReading']] for r in rows if r['evidenceCue']!='unknown']}))
    args.output.write_text(json.dumps({'shapeSha256':hashlib.sha256(raw).hexdigest(),
        'scope':'Development conjunction, not a validated sign type classifier',
        'datasets':outputs},ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__': main()
