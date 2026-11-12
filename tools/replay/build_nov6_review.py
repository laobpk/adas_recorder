"""Build a read-only evidence index from existing Nov 6 audit artifacts."""
from pathlib import Path
import json
from html import escape
ROOT=Path(__file__).resolve().parents[2]
def build():
    folder=ROOT/'reports/20261106_commute'
    lanes=json.loads((folder/'lane-review/records.json').read_text(encoding='utf-8'))
    cones=json.loads((folder/'review-samples.json').read_text(encoding='utf-8'))['cones']
    def image(path, label):
        if not (folder/path).is_file(): raise FileNotFoundError(path)
        return f'<a href="{escape(path)}"><img loading="lazy" src="{escape(path)}" alt="{escape(label)}"></a>'
    def seek(t):
        return f'<button data-seek="{float(t):.9f}">查看此帧前后视频</button>'
    cards=[]
    for r in lanes:
        t=int(r['requested']); side='左侧贴线附近' if t<300 else '右侧贴线附近'
        cards.append(f'<article data-group="lane"><h3>{side} · 请求{t}秒</h3><p>手机源帧 {r["sourceSeconds"]:.6f}s；视频差 {r["ptsErrorMs"]:.6f}ms。车轮贴线来自用户说明；彩色行段不是已确认的本车道。</p><div class="pair">'+image(f'lane-review/{t}-raw.png','原始画面')+image(f'lane-review/{t}-overlay.png','手机车道行候选')+'</div>'+seek(r['sourceSeconds'])+'</article>')
    for r in cones:
        t=int(r['requested']); group='red' if t==381 else 'construction'
        label='红灯误报' if t==381 else ('左侧施工' if t<1500 else '右侧远一车道施工附近')
        cards.append(f'<article data-group="{group}"><h3>{label} · 请求{t}秒</h3><p>手机源帧 {r["sourceSeconds"]:.6f}s；{len(r["boxes"])}个候选。直接叠加手机日志，不是PC重新检测。场景描述不是逐框真值。</p>'+image(f'cone-{t}.jpg',label)+seek(r['sourceSeconds'])+'</article>')
    dense=json.loads((folder/'lane-candidates/dense-support.json').read_text(encoding='utf-8'))['frames']
    notes={208:'没有形成跨行直线；不代表没有车道线。',210:'右侧路缘获得高支持率，不能因此认定本车道边界。',212:'临近人行横道，行段可能混入不同道路标记。',335:'左侧出现近似重复候选，不能按候选条数数车道。',337:'只形成一侧候选，不补造另一侧。',339:'候选2为横穿道路的假线，支持率仅17.2%；保留反例。'}
    pair_rows=json.loads((folder/'lane-candidates/pair-diagnostics.json').read_text(encoding='utf-8'))['frames']
    pair_by_time={r['requested']:r['pairs'] for r in pair_rows if r['requested'] is not None}
    for r in dense:
        t=r['requested']
        evidence='；'.join(f"候选{x['candidate']}：支持{x['support']['fraction']:.1%}，最长缺口{x['support']['longestUnsupportedRows']}行" for x in r['candidates']) or '无候选'
        pair_text='；'.join(str(x['candidates'])+' '+{'near_duplicate':'近似重复','crossing':'观测范围内交叉','separated':'分离','insufficient_common_support':'共同支持不足'}[x['relation']] for x in pair_by_time.get(t,[])) or '无可比较候选对'
        evidence += '。候选关系：'+pair_text
        cards.append(f'<article data-group="experiment"><h3>实验边界 · {t}秒</h3><p>{escape(notes[t])}</p><p>{escape(evidence)}</p><p>PC密集分割支持与手机九行拟合对照；支持率不是准确率。未接入默认手机算法。</p>'+image(f'lane-candidates/{t}.png','实验候选叠图')+seek(r['sourceSeconds'])+'</article>')
    cone_times={int(r['requested']):r['sourceSeconds'] for r in cones}
    for t,label in [(1045,'左侧施工'),(1743,'右侧较远施工')]:
        cards.append(f'<article data-group="experiment"><h3>实验边界 · {label} · 约{t}秒</h3><p>近处候选沿可见标线，但路缘与远处缺失仍未解决；不能确认本车道、车道间隔或安全。</p>'+image(f'cone-lane-candidate-evidence/{t}.jpg','施工实验边界')+seek(cone_times[t])+'</article>')
    fixed=json.loads((folder/'fixed-samples/labels.json').read_text(encoding='utf-8'))
    label_text={'false_positive_traffic_light':'红灯误报','cones_visible':'锥桶可见'}
    relation_text={'none':'无','left_local':'左','right_local':'右'}
    for s in fixed['samples']:
        group='red' if s['label']=='false_positive_traffic_light' else 'construction'
        cards.append(f'<article data-group="{group}"><h3>固定样本 · {escape(s["id"])} · {s["sourceSeconds"]:.3f}秒</h3><p>标签：{label_text[s["label"]]}；局部左右关系：{relation_text[s["laneRelation"]]}（不是本车道判定）。{escape(s["notes"])}</p><div class="pair">'+image(f'fixed-samples/{s["id"]}-raw.png','原始画面')+image(f'fixed-samples/{s["id"]}-overlay.png','手机候选')+'</div>'+seek(s['sourceSeconds'])+'</article>')
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>11月6日通勤证据复核</title><style>body{max-width:1400px;margin:24px auto;padding:0 18px;background:#101820;color:#edf3f8;font:16px/1.65 system-ui}a{color:#83ceff}article{background:#1d2a35;padding:18px;margin:20px 0;border-radius:12px}img{width:100%;display:block}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}button{padding:10px 18px;margin:5px;background:#234860;color:white;border:1px solid #8abbd5;border-radius:6px}button[aria-pressed=true]{background:#326e91}nav{position:sticky;top:0;background:#101820;padding:8px}article[hidden]{display:none}@media(max-width:800px){.pair{grid-template-columns:1fr}}</style><h1>11月6日通勤：画面与手机日志对照</h1><p>会话20261106_073531 · 只读复核页。约58分40秒，52787帧完整解码；车辆3385条、锥桶1129条均无错误或非法记录。此处不表示识别准确率。</p><p>贴线样本：左图原画，右图手机车道行。点击图片可查看原尺寸。两处道路不能直接假设同宽，尚未形成米制标定。施工场景用于区分邻近与更远车道障碍物，关系尚未由算法确认。</p><p>红灯可持续被误识别为锥桶；道路覆盖过滤会误伤真实施工锥桶，现有交通灯检测也未提供交叉证据，因此两种过滤均未启用。</p><p><a href="EVENING_REVIEW.md">复核清单</a> · <a href="quality.md">质量报告</a> · <a href="review-samples.json">锥桶源记录</a> · <a href="lane-review/records.json">车道源记录</a> · <a href="regression/summary.json">初始软件回归</a> · <a href="lane-candidates/README.md">候选局限</a> · <a href="dense-support-regression/summary.json">候选相关回归</a> · <a href="fixed-samples/README.md">固定复核样本</a></p><section id="clip"><h2>原始视频定位</h2><p id="video-status">点击卡片按钮定位；可自行播放核对前后过程。实验线只显示在静态证据图上。</p><video id="source-video" controls preload="none" style="width:100%;max-height:65vh"></video></section><nav aria-label="样本分类"><button data-filter="all" aria-pressed="true">全部</button><button data-filter="lane" aria-pressed="false">贴线六帧</button><button data-filter="construction" aria-pressed="false">施工</button><button data-filter="red" aria-pressed="false">红灯误报</button><button data-filter="experiment" aria-pressed="false">实验候选与反例</button></nav>'''+''.join(cards)+'''<script>const video=document.getElementById('source-video'),status=document.getElementById('video-status');let target=null;function seekVideo(){if(target===null)return;video.currentTime=target;status.textContent='已定位到源视频 '+target.toFixed(3)+' 秒；点击播放查看前后过程。';}video.addEventListener('loadedmetadata',seekVideo);video.addEventListener('error',()=>status.textContent='视频无法加载，请通过本地回放服务打开本页。');document.querySelectorAll('[data-seek]').forEach(b=>b.addEventListener('click',()=>{target=Number(b.dataset.seek);video.pause();if(!video.getAttribute('src')){video.src='/video/20261106_073531';video.load();}else if(video.readyState>=1)seekVideo();document.getElementById('clip').scrollIntoView({behavior:'smooth'});}));document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));document.querySelectorAll('article').forEach(a=>a.hidden=b.dataset.filter!=='all'&&a.dataset.group!==b.dataset.filter)}));</script></html>'''
    (folder/'index.html').write_text(page,encoding='utf-8')
    print(f'Built {len(cards)} evidence cards')
if __name__=='__main__': build()
