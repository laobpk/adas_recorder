"""Run existing perception on the exact thirteen sign-window images."""
import copy,hashlib,json,sys,uuid
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from PIL import Image
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]
sys.path.insert(0,str(ROOT/'adas-recorder/tools/replay'))
from perception import Engine,signature,write_json,output_dir
from experiment_yolop_objects import Detector
from combine_vehicle_detectors import combine
source=OUT.parent/'20261025_dual_sign_window/scan'
manifest=json.loads((source/'frames.json').read_text())
sid=manifest['sessionId'];assert signature(ROOT/sid)==manifest['sourceSignature']
if (OUT/'combined.json').exists():raise ValueError('Output exists')
engine=Engine();detector=Detector();assert detector.sha==engine.model_info['yolop-640.onnx']
general=dict(id=str(uuid.uuid4()),sessionId=sid,createdAt=datetime.now(timezone.utc).isoformat(),status='complete',
 sourceSignature=manifest['sourceSignature'],imageSize=[1280,720],params=dict(start=539.,seconds=3.25,fps=4.,threshold=.35,roiTop=.35,roiBottom=.88),
 modelSha256=engine.model_info,model='YOLOP lane + YOLOX',coordinateSpace='normalized_image',calibrationRequired=False,frames=[],progress=1)
vehicles=copy.deepcopy(general);vehicles.update(id=str(uuid.uuid4()),detectorVariant={'model':'yolop-640.onnx'})
for entry in manifest['frames']:
    path=source/entry['image'];assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['imageSha256']
    rgb=np.asarray(Image.open(path).convert('RGB'));assert rgb.shape==(720,1280,3)
    prediction=engine.infer(rgb,general['params']);prediction['time']=entry['actualTime'];general['frames'].append(prediction)
    v=copy.deepcopy(prediction);v['objects']=detector.infer(rgb,.35);vehicles['frames'].append(v)
for run in [general,vehicles]:
    run['processedFrames']=len(run['frames']);run['objectCount']=sum(len(f['objects']) for f in run['frames'])
result=combine(vehicles,general);result['displayName']='双牌同场景 · 车辆与车道（实验）'
result['sourceFramesSha256']=hashlib.sha256((source/'frames.json').read_bytes()).hexdigest()
assert signature(ROOT/sid)==result['sourceSignature']
write_json(OUT/'general.json',general);write_json(OUT/'vehicles.json',vehicles);write_json(OUT/'combined.json',result)
destination=output_dir(ROOT,sid)
write_json(destination/(result['id']+'.json'),result)
write_json(destination/(result['id']+'.meta.json'),{k:v for k,v in result.items() if k!='frames'})
print(json.dumps({'id':result['id'],'frames':result['processedFrames'],'objects':result['objectCount'],'laneFrames':sum(bool(f['lanes']) for f in result['frames'])}))
