"""Run the shadow-LDW pipeline on one session and write a self-contained result page.

Inputs are the recorded video (via the phone lane rows when the build logged them, or
via the PC lane head otherwise) and the per-session calibration if present. Output is
events.json plus an index.html with a video-seek button per event.
"""
import argparse
import csv
import json
from pathlib import Path

import av
import numpy as np
import onnxruntime as ort

import hug_boundary as hb
import shadow_ldw as sl
from perception import letterbox

ROOT = hb.ROOT
OUT = ROOT / 'reports/20261111_run_demo'
MODEL = ROOT / 'tools/replay/models/yolop-640.onnx'
ROWS = [round(0.50 + 0.03 * i, 3) for i in range(15)]


def session_dir(name):
    folder = ROOT.parent / name
    if not (folder / 'camera.mp4').is_file():
        raise SystemExit(f'no camera.mp4 in {folder}')
    return folder


def load_speeds(folder):
    origin = int(next(csv.DictReader((folder / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    speeds = []
    path = folder / 'gps.csv'
    if path.is_file():
        for row in csv.DictReader(path.open(encoding='utf-8')):
            try:
                speeds.append(((int(row['elapsed_ns']) - origin) / 1e9, float(row['speed_mps'])))
            except (KeyError, ValueError):
                continue
    speeds.sort()
    return speeds


def phone_frames(folder):
    origin = int(next(csv.DictReader((folder / 'camera_timestamps.csv').open()))['sensor_timestamp_ns'])
    frames = []
    for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and 'laneRows' in record:
            frames.append(((record['sensorTimestampNs'] - origin) / 1e9, record['laneRows']))
    frames.sort()
    return frames


def pc_rows(model, rgb):
    image, transform = letterbox(rgb, True)
    x = (image / 255 - np.array([.485, .456, .406], np.float32)) / np.array([.229, .224, .225], np.float32)
    raw = model.run(['lane_line_seg'], {model.get_inputs()[0].name: np.ascontiguousarray(x.transpose(2, 0, 1)[None])})[0]
    _, left, top, width, height = transform
    mask = raw[0, 1, top:top + height, left:left + width]
    background = raw[0, 0, top:top + height, left:left + width]
    rows = []
    for y in ROWS:
        row = int(round(y * height)) - 1
        if row < 0 or row >= height:
            continue
        lane = mask[row] > background[row]
        runs, start = [], -1
        for index in range(width + 1):
            on = index < width and lane[index]
            if on and start < 0:
                start = index
            elif not on and start >= 0:
                if index - start >= 3:
                    runs.append([start / width, index / width])
                start = -1
        rows.append({'y': y, 'runs': runs})
    return rows


def pc_frames(folder, model, start, end, hz=1.0):
    frames = []
    with av.open(str(folder / 'camera.mp4')) as container:
        stream = container.streams.video[0]
        container.seek(int(max(0.0, start - 1.0) / float(stream.time_base)), stream=stream, backward=True)
        next_sample = start
        for frame in container.decode(stream):
            pts = float(frame.pts * stream.time_base)
            if pts < start:
                continue
            if pts > end:
                break
            if pts < next_sample:
                continue
            next_sample += 1.0 / hz
            frames.append((pts, pc_rows(model, frame.to_ndarray(format='rgb24'))))
    return frames


def load_lines(name):
    path = ROOT / 'calibration/sessions' / f'{name}.json'
    if path.is_file():
        data = json.loads(path.read_text(encoding='utf-8'))
        return {'left': data['left'], 'right': data['right']}, 'session'
    return dict(sl.SIDES), 'default'


def build_page(name, events, source, calibration, out):
    cards = []
    for index, event in enumerate(events, 1):
        time = event['start']
        cards.append(
            f'<article><h3>{index:02d} · {event["side"]} · {time:.2f}s · '
            f'{"越界" if event.get("severity") == "crossed" else "紧贴"}</h3>'
            f'<p>{event["frames"]} 帧，最近 {event["minDistancePx"]} px。</p>'
            f'<img loading="lazy" src="/api/calibration/frame?session={name}&time={time:.3f}" alt="事件帧">'
            f'<button data-seek="{time:.3f}">定位视频</button></article>')
    page = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>运行结果 {name}</title>
<style>body{{max-width:1100px;margin:24px auto;padding:0 18px;background:#101820;color:#edf3f8;font:16px/1.6 system-ui}}a{{color:#83ceff}}article{{background:#1d2a35;padding:16px;margin:18px 0;border-radius:12px}}img{{width:100%;display:block;margin:8px 0}}button{{padding:8px 14px;background:#234860;color:#fff;border:1px solid #8abbd5;border-radius:6px}}</style>
<h1>LDW 运行结果 · {name}</h1>
<p>数据源：{source}；标定：{calibration}；事件 {len(events)} 个。离线观察，不接控制。</p>
<section><video id="source-video" controls preload="none" style="width:100%;max-height:65vh"></video><p id="status"></p></section>
{''.join(cards)}
<script>const v=document.getElementById('source-video'),s=document.getElementById('status');let t=null;
function seek(){{if(t===null)return;v.currentTime=t;s.textContent='已定位到 '+t.toFixed(3)+' 秒';}}
v.addEventListener('loadedmetadata',seek);v.addEventListener('error',()=>s.textContent='视频无法加载，请通过回放服务打开本页');
document.querySelectorAll('[data-seek]').forEach(b=>b.addEventListener('click',()=>{{t=Number(b.dataset.seek);v.pause();
if(!v.getAttribute('src')){{v.src='/video/{name}';v.load();}}else if(v.readyState>=1)seek();}}));</script></html>'''
    (out / 'index.html').write_text(page, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--start', type=float, default=None)
    parser.add_argument('--end', type=float, default=None)
    parser.add_argument('--mode', choices=['auto', 'phone', 'pc'], default='auto')
    parser.add_argument('--hz', type=float, default=1.0)
    parser.add_argument('--output', type=Path, default=None)
    args = parser.parse_args()
    folder = session_dir(args.session)
    out = args.output or (OUT / args.session)
    out.mkdir(parents=True, exist_ok=True)
    speeds = load_speeds(folder)
    lines, calibration = load_lines(args.session)

    phone = phone_frames(folder) if (folder / 'perception.jsonl').is_file() else []
    if args.mode in ('auto', 'phone') and phone:
        source = 'phone laneRows'
        records = phone
        if args.start is not None or args.end is not None:
            lo = args.start if args.start is not None else 0
            hi = args.end if args.end is not None else 1e9
            records = [item for item in records if lo <= item[0] <= hi]
    else:
        total = json.loads((folder / 'session.json').read_text(encoding='utf-8-sig')).get('durationSeconds') or 7200
        records = pc_frames(folder, ort.InferenceSession(str(MODEL), providers=['CPUExecutionProvider']),
                            args.start or 0.0, args.end or total, args.hz)
        source = f'PC lane head @ {args.hz:g}Hz'

    frames = []
    for time, rows in records:
        speed = sl.speed_at(speeds, time)
        sides = {side: sl.side_state(rows, side, lines[side], speed) for side in sl.SIDES}
        frames.append({'time': round(time, 3),
                       'distance': {side: sides[side]['distancePx'] for side in sl.SIDES},
                       'sides': sides, 'status': sl.frame_status(sides)})
    events = sl.build_events(frames)
    status = {}
    for frame in frames:
        status[frame['status']] = status.get(frame['status'], 0) + 1
    summary = {'session': args.session, 'source': source, 'calibration': calibration,
               'frames': len(frames), 'status': status, 'eventCount': len(events),
               'eventsBySide': {side: sum(1 for e in events if e['side'] == side) for side in sl.SIDES},
               'events': events}
    (out / 'events.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    (out / 'frames.jsonl').write_text('\n'.join(json.dumps(f, ensure_ascii=False) for f in frames), encoding='utf-8')
    build_page(args.session, events, source, calibration, out)
    print(json.dumps({key: summary[key] for key in ('source', 'calibration', 'frames', 'status', 'eventCount', 'eventsBySide')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
