import json
from pathlib import Path
from collections import Counter
from cone_lane_pairs import describe
root=Path(__file__).resolve().parents[2]/'reports/20261106_commute';source=json.loads((root/'cone-lane-candidate-evidence/results.json').read_text());frames=[]
for r in source['frames']:
 lines=[c['line'] for c in r['candidates']]
 frames.append(dict(source=r['source'],group=r['group'],items=[dict(box=i['box'],evidence=describe(i['box'][:4],lines)) for i in r['items']]))
summary={g:dict(Counter(i['evidence']['status']+':'+i['evidence']['relation'] for r in frames if r['group']==g for i in r['items'])) for g in sorted({r['group'] for r in frames})}
(root/'cone-lane-candidate-evidence/pair-relations.json').write_text(json.dumps(dict(scope='All observed-range noncrossing pair interpretations; no semantic lane assignment or filtering',summary=summary,frames=frames),indent=2),encoding='utf-8');print(json.dumps(summary))
