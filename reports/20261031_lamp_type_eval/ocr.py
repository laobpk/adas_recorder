import json,hashlib,collections
from pathlib import Path
import cv2
from rapidocr import RapidOCR
import rapidocr
p=Path('reports/20261031_lamp_type_eval');doc=json.loads((p/'cases.json').read_text());e=RapidOCR();rows=[]
for c in doc['rows']:
 im=cv2.imread(str(p/c['crop']));im=cv2.resize(im,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC);r=e(im,use_det=False,use_cls=False);text=list(r.txts or []);scores=[float(x)for x in (r.scores or [])];numeric=[t for t,s in zip(text,scores) if t.strip().isascii() and t.strip().isdigit() and 1<=len(t.strip())<=3 and s>=.8]
 rows.append(dict(id=c['id'],category=c['reviewCategory'],text=text,scores=scores,numericEvidence=numeric))
summary={cat:dict(count=sum(r['category']==cat for r in rows),numeric=sum(r['category']==cat and bool(r['numericEvidence'])for r in rows))for cat in sorted(set(r['category']for r in rows))}
models=Path(rapidocr.__file__).parent/'models';out=dict(scope='4x recognition-only; numeric score >= .8, 1..3 ASCII digits; no automatic rejection',modelHashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest()for f in models.glob('*.onnx')},rows=rows,summary=summary);(p/'ocr.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(summary)
