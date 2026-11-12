"""Experimental mobile cone log contract. Empty boxes never imply clearance."""
import json,math,statistics

def summarize(folder,origin,duration):
 path=folder/'cone-candidates.jsonl'
 out=dict(present=path.is_file(),configured=None,invalidConfiguration=False,status='not_recorded',frames=[],errors=0,invalid=0,scope='orange cone candidates only; no clearance inference',totalMedianMs=None)
 try:
  config=json.loads((folder/'perception-config.json').read_text(encoding='utf-8-sig'))
  if not isinstance(config,dict):raise ValueError('configuration')
  if 'coneExperiment' in config:
   if type(config['coneExperiment']) is not bool:raise ValueError('configuration')
   out['configured']=config['coneExperiment']
 except FileNotFoundError:pass
 except (ValueError,TypeError):out['invalidConfiguration']=True
 previous=None
 if path.is_file():
  for line in path.read_text(encoding='utf-8-sig').splitlines():
   try:
    row=json.loads(line)
    if not isinstance(row,dict):raise ValueError('row')
    if 'error' in row:
     if not isinstance(row['error'],str) or row.get('disabled') is not True:raise ValueError('error')
     out['errors']+=1;continue
    if type(row.get('schemaVersion')) is not int or row['schemaVersion']!=1 or row.get('experimental') is not True or row.get('coordinateSpace')!='normalized_camera_yuv_unrotated':raise ValueError('schema')
    sensor,received,done=[row[k] for k in ('sensorTimestampNs','receivedNs','completedNs')]
    if any(type(t) is not int or t<=0 for t in (sensor,received,done)) or not sensor<=received<=done:raise ValueError('times')
    if previous and (sensor<=previous[0] or received-previous[1]<3000000000 or done<=previous[2]):raise ValueError('order/cadence')
    w,h=row['imageWidth'],row['imageHeight']
    if any(type(v) is not int or not 0<v<=8192 for v in (w,h)):raise ValueError('dimensions')
    boxes=row['boxes']
    if not isinstance(boxes,list) or len(boxes)>10647:raise ValueError('boxes')
    for b in boxes:
     if not isinstance(b,list) or len(b)!=5 or any(type(v) not in (int,float) or not math.isfinite(v) for v in b):raise ValueError('box')
     if not(0<=b[0]<b[2]<=1 and 0<=b[1]<b[3]<=1 and 0<=b[4]<=1):raise ValueError('bounds')
    out['frames'].append(dict(source=(sensor-origin)/1e9,received=(received-origin)/1e9,completed=(done-origin)/1e9,boxes=boxes,imageSize=[w,h],totalMs=(done-received)/1e6))
    previous=(sensor,received,done)
   except (ValueError,TypeError,KeyError):out['invalid']+=1
 if out['errors']:out['status']='failed'
 elif out['invalid'] or out['invalidConfiguration']:out['status']='invalid'
 elif out['frames']:out['status']='sampled'
 elif out['configured'] is False:out['status']='disabled'
 elif out['configured'] is True:out['status']='no_samples'
 if out['frames']:out['totalMedianMs']=statistics.median(f['totalMs'] for f in out['frames'])
 return out
