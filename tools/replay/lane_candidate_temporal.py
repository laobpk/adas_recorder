"""Adjacent-frame geometric agreement, not identity tracking or ego-lane proof."""
def compare(previous,current,elapsed,max_gap=1.5,tolerance=.03,min_span=.1):
 if not 0<elapsed<=max_gap:return dict(status='unknown',reason='time_gap',matches=[])
 edges=[]
 for i,a in enumerate(previous):
  for j,b in enumerate(current):
   lo=max(a['yMin'],b['yMin']);hi=min(a['yMax'],b['yMax'])
   if hi-lo<min_span:continue
   distance=max(abs((a['slope']-b['slope'])*y+a['intercept']-b['intercept']) for y in (lo,hi))
   if distance<=tolerance:edges.append(dict(previous=i,current=j,maxSeparation=distance,yMin=lo,yMax=hi))
 # Mutual uniqueness: ambiguity is retained, no greedy identity assignment.
 matches=[e for e in edges if sum(x['previous']==e['previous'] for x in edges)==1 and sum(x['current']==e['current'] for x in edges)==1]
 return dict(status='observed',matches=matches,ambiguousEdges=[e for e in edges if e not in matches],unmatchedCurrent=[j for j in range(len(current)) if not any(e['current']==j for e in edges)],meaning='Geometric agreement only; no propagation, identity or ego-lane claim')
