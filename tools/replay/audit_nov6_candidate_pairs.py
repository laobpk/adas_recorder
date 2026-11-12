"""Compare saved candidate geometry without rerunning or modifying inference."""
import json
from collections import Counter
from pathlib import Path
from lane_row_candidates import pair_diagnostics
ROOT=Path(__file__).resolve().parents[2]/'reports/20261106_commute'
def main():
 results=[]
 for name in ('lane-candidates','cone-lane-candidate-evidence'):
  source=json.loads((ROOT/name/'results.json').read_text())
  for r in source if isinstance(source,list) else source['frames']:
   lines=r['candidates'] if name=='lane-candidates' else [x['line'] for x in r['candidates']]
   pairs=pair_diagnostics(lines)
   results.append(dict(dataset=name,source=r.get('source',r.get('sourceSeconds')),requested=r.get('requested'),group=r.get('group','touch_samples'),candidates=len(lines),pairs=pairs))
 summary={g:dict(Counter(p['relation'] for r in results if r['group']==g for p in r['pairs'])) for g in sorted({r['group'] for r in results})}
 report=dict(scope='Candidate topology only; not lane count. Preserve crossing and near duplicates for review; forks and merges can legitimately cross in projection.',parameters=dict(duplicateDistance=.015,minCommonSpan=.1),summary=summary,frames=results)
 (ROOT/'lane-candidates/pair-diagnostics.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(summary))
 for r in results:
  if r['requested'] is not None:print(r['requested'],[p['relation'] for p in r['pairs']])
if __name__=='__main__':main()
