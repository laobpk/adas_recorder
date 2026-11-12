"""Render the LDW state/UNKNOWN report as a read-only page."""
import json
from html import escape
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import av

import hug_boundary as hb
import shadow_ldw as sl

OUT = hb.ROOT / 'reports/20261108_ldw_state'
FRAMES = OUT / 'frames'
STATE_TEXT = {'clear': '正常', 'near': '紧贴', 'crossed': '越界', 'unknown': '未知', 'partial': '单侧'}
REASON_TEXT = {'ok': '', 'no_line': '本帧无车道线', 'line_not_near_boundary': '边界附近无候选',
               'too_few_rows': '有效行不足', 'mixed_lines': '多线混杂'}


def draw(image, left, right, fit_left, fit_right):
    drawer = ImageDraw.Draw(image)
    for y in np.arange(0.58, 0.84, 0.01):
        drawer.ellipse([hb.at(left, y) * 1280 - 3, y * 720 - 3, hb.at(left, y) * 1280 + 3, y * 720 + 3], fill=(0, 255, 0))
        drawer.ellipse([hb.at(right, y) * 1280 - 3, y * 720 - 3, hb.at(right, y) * 1280 + 3, y * 720 + 3], fill=(255, 0, 255))
        if fit_left:
            drawer.ellipse([hb.at(fit_left, y) * 1280 - 3, y * 720 - 3, hb.at(fit_left, y) * 1280 + 3, y * 720 + 3], fill=(255, 220, 0))
        if fit_right:
            drawer.ellipse([hb.at(fit_right, y) * 1280 - 3, y * 720 - 3, hb.at(fit_right, y) * 1280 + 3, y * 720 + 3], fill=(0, 200, 255))


def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    summary = json.loads((OUT / 'events.json').read_text(encoding='utf-8'))
    events = summary['events']
    lines, _ = sl.load_lines()
    left = lines['left']
    right = lines['right']
    records = hb.load_rows()
    cards = []
    with av.open(str(hb.SESSION / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        for index, event in enumerate(events, 1):
            time = event['start']
            _, rows = min(records, key=lambda item: abs(item[0] - time))
            fit_left, _ = sl.fit_side(rows, left, 'left')
            fit_right, _ = sl.fit_side(rows, right, 'right')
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
            draw(image, left, right, fit_left, fit_right)
            name = f'{index:02d}-{event["side"]}-{time:.1f}.png'
            image.save(FRAMES / name)
            cards.append(
                f'<article><h3>{event["side"]} 侧 · {time:.2f} 秒 · {"持续越界候选" if event["severity"] == "crossed" else "紧贴"}</h3>'
                f'<p>事件内 {event["frames"]} 个观测，越界 {event["crossedFrames"]} 帧、最长连续 {event["maxConsecutiveCrossed"]} 帧；最近 {event["minDistancePx"]} px。绿/品红=固定边界，黄/青=当帧拟合线。</p>'
                f'<a href="frames/{name}"><img loading="lazy" src="frames/{name}" alt="事件帧"></a>'
                f'<button data-seek="{time:.3f}">查看此帧前后视频</button></article>')
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LDW 状态与未知原因</title><style>body{max-width:1100px;margin:24px auto;padding:0 18px;background:#101820;color:#edf3f8;font:16px/1.65 system-ui}a{color:#83ceff}article{background:#1d2a35;padding:18px;margin:20px 0;border-radius:12px}img{width:100%;display:block}button{padding:8px 14px;margin:8px 4px;background:#234860;color:white;border:1px solid #8abbd5;border-radius:6px}</style><h1>LDW 状态与未知原因（只读）</h1><p>会话 20261106_073531。每帧按侧输出 clear/near/crossed/unknown，unknown 带原因（无标线、边界附近无候选、有效行不足、多线混杂）。离线观察，不接控制。</p><p><a href="events.json">汇总 JSON</a> · <a href="frames.jsonl">逐帧状态</a> · <a href="README.md">说明</a></p><section><video id="source-video" controls preload="none" style="width:100%;max-height:65vh"></video><p id="status"></p></section>''' + ''.join(cards) + '''<script>const v=document.getElementById('source-video'),s=document.getElementById('status');let t=null;function seek(){if(t===null)return;v.currentTime=t;s.textContent='已定位到 '+t.toFixed(3)+' 秒';}v.addEventListener('loadedmetadata',seek);v.addEventListener('error',()=>s.textContent='视频无法加载，请通过回放服务打开本页');document.querySelectorAll('[data-seek]').forEach(b=>b.addEventListener('click',()=>{t=Number(b.dataset.seek);v.pause();if(!v.getAttribute('src')){v.src='/video/20261106_073531';v.load();}else if(v.readyState>=1)seek();}));</script></html>'''
    (OUT / 'index.html').write_text(page, encoding='utf-8')
    print(f'rendered {len(cards)} events')


if __name__ == '__main__':
    main()
