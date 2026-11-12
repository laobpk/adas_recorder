import sys,json,collections
from pathlib import Path
import cv2,numpy as np
from PIL import Image
sys.path.insert(0,'tools/replay');from signal_merge import merge
src=Path('reports/20261031_signal_windows');out=Path('reports/20261031_signal_merge');rows=[]
for source,name in [('baseline','light_candidates.json'),('roi','roi_candidates.json')]:
 for i,r in enumerate(json.loads((src/name).read_text())):
  obj=r['object'] if source=='baseline' else r
  rows.append(dict(session='20261031_175639',time=r['time'],source=source,index=i,box=obj['box'],score=obj['score'],file=r['file']))
merged=merge(rows);review={(r['method'],r['index']):r['visualCategory'] for r in json.loads((src/'visual_review.json').read_text())};evaluation=[]
for i,r in enumerate(merged):
 im=Image.open(src/r['members'][0]['file']);w,h=im.size;b=r['box'];crop=im.crop((int(b[0]*w),int(b[1]*h),max(int(b[0]*w)+1,int(b[2]*w)),max(int(b[1]*h)+1,int(b[3]*h))));crop.save(out/f'crop-{i:02}.png');rgb=np.asarray(crop);hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
 mask=((hsv[:,:,1]>80)&(hsv[:,:,2]>160)&((hsv[:,:,0]<12)|(hsv[:,:,0]>168))).astype('uint8')
 n,lab,stats,cent=cv2.connectedComponentsWithStats(mask,8);parts=[s for s in stats[1:] if s[4]>=max(3,mask.size*.015)]
 tall=[s for s in parts if s[3]>s[2]*1.2 and s[3]>=mask.shape[0]*.3]
 # Fixed crude probe, never filters candidates or provides actual digit OCR.
 suspect=len(tall)>=2
 cats=sorted(set(review[(x['source'],x['index'])] for x in r['members']))
 r.update(crop=f'crop-{i:02}.png',structureProbe=dict(countdownSuspect=suspect,redComponents=len(parts),tallRedComponents=len(tall)),visualCategories=cats)
 evaluation.append(dict(categories=cats,suspect=suspect))
assert sum(len(r['members'])for r in merged)==len(rows)
for r in rows:assert any(r in x['members']for x in merged)
summary=dict(input=len(rows),merged=len(merged),paired=sum(len(r['members'])==2 for r in merged),countdownVisual=sum('countdown'in r['visualCategories'] for r in merged),countdownFlagged=sum('countdown'in r['visualCategories'] and r['structureProbe']['countdownSuspect'] for r in merged),otherFlagged=sum('countdown'not in r['visualCategories'] and r['structureProbe']['countdownSuspect']for r in merged))
(out/'merged.json').write_text(json.dumps(merged,indent=2),encoding='utf-8');(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(summary)
body='<!doctype html><meta charset="utf-8"><title>灯候选合并实验</title><style>body{font:16px sans-serif;margin:24px}main{display:flex;flex-wrap:wrap;gap:12px}article{width:220px;padding:10px;border:1px solid #ccc}img{height:110px;max-width:210px;object-fit:contain}p{line-height:1.5}</style><h1>双分支合并与倒计时探针</h1><p>保留所有来源。目视类别是开发标记，不是自动识别结果。结构探针不删候选，不输出通行状态。</p><main>'
for i,r in enumerate(merged):body+=f'<article><img src="{r["crop"]}"><p>#{i} {r["time"]:.2f}s<br>来源：{", ".join(x["source"] for x in r["members"])}<br>目视：{", ".join(r["visualCategories"])}<br>倒计时疑点：{r["structureProbe"]["countdownSuspect"]}</p></article>'
(out/'index.html').write_text(body+'</main>',encoding='utf-8')
