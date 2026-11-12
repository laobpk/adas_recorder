import json,sys,hashlib
from pathlib import Path
import numpy as np,av,onnxruntime as ort
sys.path.insert(0,'tools/replay');from perception import letterbox
out=Path('reports/20261031_full_output');out.mkdir(exist_ok=True);model=Path('tools/replay/models/yolop-640.onnx');e=ort.InferenceSession(str(model),providers=['CPUExecutionProvider']);cases=[]
for name,sid,t in [('day','20261022_073907',539),('night','20261020_202922',1800),('occlusion','20261021_073437',2125.4)]:
 with av.open(str(Path('..')/sid/'camera.mp4')) as c:
  st=c.streams.video[0];zero=float((st.start_time or 0)*st.time_base);c.seek(int((t+zero)/st.time_base),stream=st,backward=True);f=next(f for f in c.decode(video=0) if float(f.pts*f.time_base)-zero>=t);rgb=f.to_ndarray(format='rgb24')
 image,tr=letterbox(rgb,True);x=(image/255-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32);x=np.ascontiguousarray(x.transpose(2,0,1)[None]);x.tofile(out/(name+'-input.bin'));raw=e.run(None,{e.get_inputs()[0].name:x});outputs=[]
 for spec,value in zip(e.get_outputs(),raw):
  value.tofile(out/(name+'-'+spec.name+'-pc.bin'));outputs.append(dict(name=spec.name,shape=list(value.shape)))
 cases.append(dict(name=name,session=sid,time=float(f.pts*f.time_base)-zero,inputSha256=hashlib.sha256(x.tobytes()).hexdigest(),outputs=outputs))
(out/'full-reference.json').write_text(json.dumps(dict(modelSha256=hashlib.sha256(model.read_bytes()).hexdigest(),runtime=ort.__version__,cases=cases),indent=2))
