"""Frozen full-frame proposal model, 539..542s at 4fps; retain empty frames."""
import ast,hashlib,json,sys
from pathlib import Path
import av,numpy as np,onnxruntime as ort
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
REPLAY=ROOT/'adas-recorder/tools/replay'
sys.path.insert(0,str(REPLAY))
from experiment_sign_detector import MODEL_SHA,prepare,decode
from mine_perception_cases import extract
from perception import signature
folder=ROOT/'20261022_073907'
destination=OUT/'scan'
if destination.exists():raise ValueError('Output exists')
model=REPLAY/'models/vtsr-experiment/vtsr_int8.onnx'
assert hashlib.sha256(model.read_bytes()).hexdigest()==MODEL_SHA
opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
engine=ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider'])
names=ast.literal_eval(engine.get_modelmeta().custom_metadata_map['names'])
assert names[17]=='P-127'
original=signature(folder);destination.mkdir(parents=True)
frames=[];cases=[]
with av.open(str(folder/'camera.mp4')) as container:
    stream=container.streams.video[0]
    for index,t in enumerate(np.arange(539,542.01,.25)):
        image,actual=extract(container,stream,float(t));rgb=np.asarray(image)
        tensor,transform=prepare(rgb)
        predictions=decode(engine.run(None,{engine.get_inputs()[0].name:tensor})[0],transform,names)
        filename=f'frame-{index:02d}.png';image.save(destination/filename)
        frame={'actualTime':actual,'image':filename,'imageSha256':hashlib.sha256((destination/filename).read_bytes()).hexdigest()}
        frames.append(dict(index=index,requestedTime=float(t),actualTime=actual,**{k:v for k,v in frame.items() if k!='actualTime'},predictions=predictions))
        for obj in predictions:
            if obj['modelClass']=='P-127':cases.append(dict(id=f'case-{len(cases):03d}',sessionId=folder.name,time=actual,box=obj['box'],frame=frame,groundTruth=False,proposalSource='full_frame',proposalModelScore=obj['score']))
assert signature(folder)==original
common=dict(sessionId=folder.name,sourceSignature=original,modelSha256=MODEL_SHA,scope='Fixed 13-frame development window; not accuracy truth')
(destination/'frames.json').write_text(json.dumps(dict(common,frames=frames),indent=2))
(destination/'cases.json').write_text(json.dumps(dict(common,cases=cases),indent=2))
print(json.dumps({'frames':len(frames),'proposals':len(cases)}))
