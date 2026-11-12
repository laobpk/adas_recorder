"""Render shadow-FCW events with the lead box and a video seek button."""
import json
from pathlib import Path

from PIL import Image, ImageDraw
import av

import hug_boundary as hb
import shadow_fcw as sf

OUT = hb.ROOT / 'reports/20261107_fcw_shadow'
FRAMES = OUT / 'frames'


def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    events = json.loads((OUT / 'events.json').read_text(encoding='utf-8'))['events']
    rows = sf.load_records()
    cards = []
    with av.open(str(hb.SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, event in enumerate(events[:14], 1):
            target = min(rows, key=lambda r: abs(r['time'] - event['start']))
            previous = None
            for record in rows:
                if record is target:
                    break
                previous = sf.pick_lead(record['boxes'], previous)
            lead = sf.pick_lead(target['boxes'], previous)
            time = target['time']
            container.seek(int(max(0.0, time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
            best, delta = None, 1e9
            for frame in container.decode(stream):
                pts = float(frame.pts * stream.time_base)
                if abs(pts - time) < delta:
                    best, delta = frame, abs(pts - time)
                if pts > time + 0.07:
                    break
            if best is None:
                continue
            image = Image.fromarray(best.to_ndarray(format='rgb24'))
            if lead:
                draw = ImageDraw.Draw(image)
                rect = [lead['x1'] * 1280, lead['y1'] * 720, lead['x2'] * 1280, lead['y2'] * 720]
                draw.rectangle(rect, outline=(255, 170, 0), width=4)
                draw.text((rect[0], max(0, rect[1] - 16)), f'TTC {event["minTtcS"]:.2f}s', fill=(255, 235, 120))
            name = f'{index:02d}-{time:.1f}.png'
            image.save(FRAMES / name)
            cards.append(
                f'<article><h3>跟车 · {time:.2f} 秒 · 最小 TTC {event["minTtcS"]:.2f} s</h3>'
                f'<p>连续 {event["frames"]} 帧 TTC 低于 3 秒；框高增长率估计，非米制距离。</p>'
                f'<a href="frames/{name}"><img loading="lazy" src="frames/{name}" alt="跟车帧"></a>'
                f'<button data-seek="{time:.3f}">查看此帧前后视频</button></article>')
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>影子跟车事件</title><style>body{max-width:1100px;margin:24px auto;padding:0 18px;background:#101820;color:#edf3f8;font:16px/1.65 system-ui}a{color:#83ceff}article{background:#1d2a35;padding:18px;margin:20px 0;border-radius:12px}img{width:100%;display:block}button{padding:8px 14px;margin:8px 4px;background:#234860;color:white;border:1px solid #8abbd5;border-radius:6px}</style><h1>影子跟车事件（只读）</h1><p>会话 20261106_073531。橙色框为当前前车，TTC 由框高增长率估计（尺度不变），不是米制车距。离线观察，不接控制。</p><p><a href="events.json">事件 JSON</a> · <a href="frames.jsonl">逐帧 TTC</a> · <a href="README.md">说明与限制</a></p><section><video id="source-video" controls preload="none" style="width:100%;max-height:65vh"></video><p id="status"></p></section>''' + ''.join(cards) + '''<script>const v=document.getElementById('source-video'),s=document.getElementById('status');let t=null;function seek(){if(t===null)return;v.currentTime=t;s.textContent='已定位到 '+t.toFixed(3)+' 秒';}v.addEventListener('loadedmetadata',seek);v.addEventListener('error',()=>s.textContent='视频无法加载，请通过回放服务打开本页');document.querySelectorAll('[data-seek]').forEach(b=>b.addEventListener('click',()=>{t=Number(b.dataset.seek);v.pause();if(!v.getAttribute('src')){v.src='/video/20261106_073531';v.load();}else if(v.readyState>=1)seek();}));</script></html>'''
    (OUT / 'index.html').write_text(page, encoding='utf-8')
    print(f'rendered {len(cards)} events')


if __name__ == '__main__':
    main()
