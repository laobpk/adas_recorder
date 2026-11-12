import json,hashlib,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,'tools/replay');from experiment_yolop_objects import decode
out=Path('reports/20261031_full_output');ref=json.loads((out/'full-reference.json').read_text());report=json.loads((out/'full-report.json').read_text());rows=[]
for case in ref['cases']:
 for spec in case['outputs']:
  name=case['name'];key=spec['name'];p=out/(name+'-'+key+'-android.bin');record=next(x for x in report['outputs'] if x['case']==name and x['output']==key);assert hashlib.sha256(p.read_bytes()).hexdigest()==record['sha256'];assert record['shape']==spec['shape']
  a=np.fromfile(out/(name+'-'+key+'-pc.bin'),np.float32).reshape(spec['shape']);b=np.fromfile(p,np.float32).reshape(spec['shape']);assert np.isfinite(b).all();diff=np.abs(a-b);r=dict(case=name,output=key,elements=a.size,maxAbsError=float(diff.max()),meanAbsError=float(diff.mean()))
  if key.endswith('_seg'):
   m=a[0,1,140:500]>a[0,0,140:500];n=b[0,1,140:500]>b[0,0,140:500];r.update(maskDisagreePixels=int((m!=n).sum()),maskPixels=m.size)
  else:
   aa=decode(a[0],(640,360),(1,0,140,640,360),.35);bb=decode(b[0],(640,360),(1,0,140,640,360),.35);r.update(pcBoxes=len(aa),phoneBoxes=len(bb));assert len(aa)==len(bb);r['maxBoxDiff']=max([max(abs(x-y) for x,y in zip(v['box'],w['box'])) for v,w in zip(aa,bb)] or [0])
  rows.append(r)
(out/'comparison.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
