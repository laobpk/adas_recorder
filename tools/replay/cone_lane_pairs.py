"""All supported candidate-pair interpretations; no ego/path assignment."""
from lane_row_candidates import pair_diagnostics
from evaluate_vehicles import box_valid

def describe(box,lines):
 if not box_valid(box):raise ValueError('Normalized box required')
 y=box[3];lo=box[0]+.2*(box[2]-box[0]);hi=box[2]-.2*(box[2]-box[0]);interpretations=[]
 for pair in pair_diagnostics(lines):
  if pair['relation']!='separated' or not pair['yMin']<=y<=pair['yMax']:continue
  bounds=sorted(lines[i]['slope']*y+lines[i]['intercept'] for i in pair['candidates'])
  left,right=bounds
  if not 0<=left<right<=1:continue
  rel='inside_pair' if lo>=left and hi<=right else 'left_of_pair' if hi<left else 'right_of_pair' if lo>right else 'crosses_boundary'
  interpretations.append(dict(candidates=pair['candidates'],relation=rel,left=left,right=right,y=y))
 relations={x['relation'] for x in interpretations}
 return dict(status='unknown' if not relations else 'ambiguous' if len(relations)>1 else 'consistent',relation=next(iter(relations)) if len(relations)==1 else 'unknown',interpretations=interpretations,egoLane='unknown',laneDistance='unknown',meaning='Agreement among available fitted pairs only; may omit true boundaries or include road edges')
