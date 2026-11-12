import sys,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,'tools/replay');from perception import Engine
out=Path('reports/20261031_scene_inventory');rows=json.loads((out/'frames.json').read_text());engine=Engine();candidates=[]
for r in rows:
 im=Image.open(out/r['file']);objects=engine.infer_objects(np.asarray(im),.25);r['objects']=objects
 for ob in objects:
  if ob.get('class')=='traffic light' or ob.get('label')=='traffic light' or ob.get('classId')==9:candidates.append(dict(time=r['time'],file=r['file'],object=ob))
(out/'detections.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');(out/'light_candidates.json').write_text(json.dumps(candidates,indent=2),encoding='utf-8');print('frames',len(rows),'light candidates',len(candidates));print(json.dumps(rows[6]['objects']))
