import urllib.request,json,hashlib
from pathlib import Path
op=urllib.request.build_opener(urllib.request.ProxyHandler({'https':'http://127.0.0.1:7890'}));repo='AutowareFoundation/tensorrt_yolox';d=json.load(op.open('https://huggingface.co/api/models/'+repo,timeout=20));rev=d['sha'];out=Path('tools/replay/models/autoware-detector-experiment');out.mkdir(exist_ok=True);files=[]
for name in ['README.md','car_ped_tl_detector_labels.txt','yolox_s_car_ped_tl_detector_960_960_batch_1.onnx']:
 u=f'https://huggingface.co/{repo}/resolve/{rev}/{name}';data=op.open(u,timeout=50).read();(out/name).write_bytes(data);files.append(dict(file=name,url=u,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()));print(name,len(data),flush=True)
(out/'source.json').write_text(json.dumps(dict(revision=rev,files=files),indent=2),encoding='utf-8')
import onnxruntime as ort
try:
 e=ort.InferenceSession(str(out/files[-1]['file']),providers=['CPUExecutionProvider']);print([(x.name,x.shape)for x in e.get_inputs()],[(x.name,x.shape)for x in e.get_outputs()])
except Exception as err:print('LOAD ERROR',str(err));Path('reports/20261101_signal_detector/load_error.txt').write_text(str(err),encoding='utf-8')
