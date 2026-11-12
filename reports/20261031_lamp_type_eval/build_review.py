import sys,json,html,hashlib
from pathlib import Path
sys.path.insert(0,'tools/replay');from lamp_evidence import assemble
p=Path('reports/20261031_lamp_type_eval');doc=json.loads((p/'cases.json').read_text(encoding='utf-8'));ocr=json.loads((p/'ocr.json').read_text(encoding='utf-8'));index={r['id']:r for r in ocr['rows']};results=[]
for c in doc['rows']:
 assert hashlib.sha256((p/c['crop']).read_bytes()).hexdigest()==c['cropSha256']
 results.append(assemble(c,index[c['id']]))
assert len(results)==50 and sum(r['numericDisplaySuspect']for r in results)==2
(p/'evidence.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
body='''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>灯体与数字证据复核</title><style>body{font:16px sans-serif;margin:24px;background:#f5f6f8;color:#17212b}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}article{background:white;padding:15px;border-radius:8px}img{height:120px;max-width:100%;object-fit:contain}p{line-height:1.6}button{padding:10px;margin:4px}article[hidden]{display:none}</style><h1>灯体与数字证据复核</h1><p>50个开发候选全部保留；2个有数字显示疑点。灯色高分不证明是信号灯，OCR未读到数字也不能证明是灯体。目视类别仅作开发对照，未参与证据判定。</p><button onclick="show(false)">全部50个候选</button><button onclick="show(true)">仅2个数字疑点</button><p id="count">显示50个候选</p><main>'''
labels={'signal_body':'灯体候选','countdown':'倒计时','illumination':'照明/光晕','housing_unknown':'灯壳、状态未知','road_sign':'标牌','uncertain':'不确定'}
for c,r in zip(doc['rows'],results):
 raw=index[c['id']];digits='、'.join(x['text'] for x in r['numericReadings'])or'无可靠数字证据';readings='；'.join(f'{t} ({s:.2f})'for t,s in zip(raw['text'],raw['scores']))or'无输出'
 body+=f'''<article data-numeric="{int(r['numericDisplaySuspect'])}"><img src="{c['crop']}"><h3>#{c['id']} · {c['time']:.2f}秒</h3><p>目视类别：{labels[c['reviewCategory']]}<br>灯色模型：{html.escape(c['modelLabel'])}（原始分数{c['rawScore']:.3f}）<br>OCR：{html.escape(readings)}<br>数字证据：{html.escape(digits)}</p><strong>灯体身份、有效灯态、本车适用性：未知</strong></article>'''
body+='''</main><script>function show(only){let n=0;document.querySelectorAll('article').forEach(e=>{e.hidden=only&&e.dataset.numeric!=='1';if(!e.hidden)n++});document.querySelector('#count').textContent='显示'+n+'个候选'}</script>'''
(p/'index.html').write_text(body,encoding='utf-8');print('50 records preserved; 2 numeric flags; source hashes verified')

