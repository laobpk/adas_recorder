"""Autoware cropped-ROI classifier experiment; no effective signal state."""
import json,hashlib,time
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

PROJECT=Path(__file__).resolve().parents[2]

def prepare(rgb):
    if rgb.dtype!=np.uint8 or rgb.ndim!=3 or rgb.shape[2]!=3 or not rgb.size:raise ValueError('Expected RGB uint8')
    h,w=rgb.shape[:2];scale=min(224/w,224/h)
    resized=cv2.resize(rgb,(max(1,int(w*scale)),max(1,int(h*scale))),interpolation=cv2.INTER_LINEAR)
    canvas=np.zeros((224,224,3),np.uint8);canvas[:resized.shape[0],:resized.shape[1]]=resized
    x=(canvas.astype(np.float32)-np.array([123.675,116.28,103.53],np.float32))/np.array([58.395,57.12,57.375],np.float32)
    return np.ascontiguousarray(x.transpose(2,0,1)[None])

def main():
    directory=PROJECT/'tools/replay/models/autoware-signal-experiment'
    source=json.loads((directory/'source.json').read_text(encoding='utf-8'))
    for f in source['files']:
        if hashlib.sha256((directory/f['file']).read_bytes()).hexdigest()!=f['sha256']:raise ValueError('Model source changed')
    opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
    e=ort.InferenceSession(str(directory/'traffic_light_classifier_mobilenetv2_batch_1.onnx'),opts,providers=['CPUExecutionProvider'])
    labels=(directory/'lamp_labels.txt').read_text().splitlines()
    if e.get_inputs()[0].shape!=[1,3,224,224] or len(labels)!=11:raise ValueError('Unexpected schema')
    out=PROJECT/'reports/20261030_signal_inventory';doc=json.loads((out/'structure_cases.json').read_text(encoding='utf-8'));rows=[]
    for c in doc['cases']:
        p=out/c['crop']
        if hashlib.sha256(p.read_bytes()).hexdigest()!=c['cropSha256']:raise ValueError('Crop changed')
        rgb=np.asarray(Image.open(p).convert('RGB'));start=time.perf_counter()
        raw=e.run(None,{e.get_inputs()[0].name:prepare(rgb)})[0]
        if raw.shape!=(1,11) or not np.isfinite(raw).all():raise ValueError('Invalid output')
        idx=int(raw[0].argmax())
        r=dict(c,modelLabel=labels[idx],rawScore=float(raw[0,idx]),rawScores=raw[0].tolist(),elapsedMs=(time.perf_counter()-start)*1000,signalState='unknown',applicability='unknown')
        rows.append(r);print(c['id'],r['modelLabel'],round(r['rawScore'],3),flush=True)
    (out/'autoware_classifier.json').write_text(json.dumps(dict(source=source,preprocessing='RGB; top-left letterbox black to 224; upstream mean/std; no extra softmax',rows=rows),ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
