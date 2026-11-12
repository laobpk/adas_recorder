import sys,json,hashlib,collections
from pathlib import Path
import numpy as np
from PIL import Image
import onnxruntime as ort
sys.path.insert(0,'tools/replay');from experiment_autoware_signal import prepare
src=Path('reports/20261031_signal_merge');out=Path('reports/20261031_lamp_type_eval');model=Path('tools/replay/models/autoware-signal-experiment');provenance=json.loads((model/'source.json').read_text())
for f in provenance['files']:assert hashlib.sha256((model/f['file']).read_bytes()).hexdigest()==f['sha256']
opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1;e=ort.InferenceSession(str(model/'traffic_light_classifier_mobilenetv2_batch_1.onnx'),opts,providers=['CPUExecutionProvider']);labels=(model/'lamp_labels.txt').read_text().splitlines();rows=[]
for i,r in enumerate(json.loads((src/'merged.json').read_text())):
 cats=r['visualCategories'];category='uncertain'
 if len(cats)==1:category={'signal_candidate':'signal_body','countdown':'countdown','illumination_or_glow':'illumination','road_sign':'road_sign','signal_housing_state_unknown':'housing_unknown'}.get(cats[0],'uncertain')
 crop=src/r['crop'];rgb=np.asarray(Image.open(crop).convert('RGB'));scores=e.run(None,{e.get_inputs()[0].name:prepare(rgb)})[0][0];assert np.isfinite(scores).all();idx=int(scores.argmax())
 rows.append(dict(id=i,session=r['session'],time=r['time'],box=r['box'],crop='../20261031_signal_merge/'+r['crop'],cropSha256=hashlib.sha256(crop.read_bytes()).hexdigest(),reviewCategory=category,reviewStatus='assistant-development-label-not-independent-ground-truth',modelLabel=labels[idx],rawScore=float(scores[idx]),signalState='unknown',applicability='unknown'))
summary={}
for category in sorted(set(r['reviewCategory']for r in rows)):
 rs=[r for r in rows if r['reviewCategory']==category];summary[category]=dict(count=len(rs),labels=dict(collections.Counter(r['modelLabel']for r in rs)))
(out/'cases.json').write_text(json.dumps(dict(modelSource=provenance,rows=rows,summary=summary),ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,indent=2))
body='<!doctype html><meta charset="utf-8"><title>灯体类别评估</title><style>body{font:16px sans-serif;margin:24px}main{display:flex;flex-wrap:wrap;gap:12px}article{width:220px;border:1px solid #ccc;padding:10px}img{height:120px;max-width:210px;object-fit:contain}</style><h1>灯体类别与灯色模型输出</h1><p>50个开发候选；人工类别不是模型输出；灯色分类不能证明是灯体。所有本车适用性保持未知。</p><main>'
for r in rows:body+=f'<article><img src="{r["crop"]}"><p>#{r["id"]} {r["time"]:.2f}s<br>目视类别：{r["reviewCategory"]}<br>模型：{r["modelLabel"]}<br>原始分数：{r["rawScore"]:.3f}</p></article>'
(out/'index.html').write_text(body+'</main>',encoding='utf-8')
