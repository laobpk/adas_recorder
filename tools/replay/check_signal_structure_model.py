import ast,json,hashlib,sys
from pathlib import Path
import onnxruntime as ort
import numpy as np
from PIL import Image
sys.path.insert(0,'tools/replay')
from experiment_sign_detector import prepare,decode,MODEL_SHA
model=Path('tools/replay/models/vtsr-experiment/vtsr_int8.onnx');assert hashlib.sha256(model.read_bytes()).hexdigest()==MODEL_SHA
opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
e=ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider']);names=ast.literal_eval(e.get_modelmeta().custom_metadata_map['names']);print(names,flush=True)
out=Path('reports/20261030_signal_inventory');rows=json.loads((out/'reviewed.json').read_text(encoding='utf-8'));result=[]
for r in rows:
 if r['visualReview']['label']=='excluded_old_defocused_night':continue
 p=out/r['crop'];rgb=np.asarray(Image.open(p).convert('RGB'));tensor,transform=prepare(rgb);raw=e.run(None,{e.get_inputs()[0].name:tensor})[0];pred=decode(raw,transform,names)
 result.append(dict(index=r['index'],crop=r['crop'],cropSha256=hashlib.sha256(p.read_bytes()).hexdigest(),predictions=pred,signalState='unknown'))
 print(r['index'],[(x['modelClass'],round(x['score'],2)) for x in pred],flush=True)
(out/'structure_model.json').write_text(json.dumps(dict(modelSha256=MODEL_SHA,scope='expanded crop sign counter-evidence only; no facing classifier',rows=result),ensure_ascii=False,indent=2),encoding='utf-8')
