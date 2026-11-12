"""Read-only recording audit. MP4 decoding is explicit, never done in HTTP requests."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

import phone_quality
import cone_quality


def finite(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def stats(values):
    a = sorted(v for v in values if v is not None and math.isfinite(v))
    if not a:
        return None
    # Linear interpolation, identical to numpy's default percentile method.
    i = (len(a)-1)*.95
    p95 = a[int(i)] + (a[math.ceil(i)]-a[int(i)])*(i-int(i))
    return dict(count=len(a), min=a[0], median=statistics.median(a), p95=p95, max=a[-1])


def timeline(times, threshold=.2):
    deltas = [b-a for a, b in zip(times, times[1:])]
    return dict(count=len(times), first=times[0] if times else None,
                last=times[-1] if times else None, intervalSeconds=stats(deltas),
                nonIncreasing=sum(d <= 0 for d in deltas), thresholdSeconds=threshold,
                gaps=[dict(start=a, end=b, seconds=b-a)
                      for a, b in zip(times, times[1:]) if b-a > threshold])


def stop_summary(path):
    result = dict(present=path.is_file(), invalid=0, requestNs=None,
                  savedNs=None, totalMs=None, stages=[], incomplete=[])
    if not path.is_file():
        return result
    active = {}
    previous = None
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        try:
            row = json.loads(line)
            t, phase = row['elapsedNs'], row['phase']
            if type(t) is not int or t <= 0 or not isinstance(phase, str):
                raise ValueError('invalid stage')
            if previous is not None and t < previous:
                raise ValueError('nonmonotonic stage')
            previous = t
            if phase.startswith('stop_intent_received_ns='):
                request = int(phase.split('=', 1)[1])
                if not 0 < request <= t or result['requestNs'] is not None:
                    raise ValueError('invalid/duplicate stop request')
                result['requestNs'] = request
            elif phase.endswith('_begin'):
                name = phase[:-6]
                if name in active:
                    raise ValueError('duplicate begin')
                active[name] = t
            elif phase.endswith('_end'):
                name = phase[:-4]
                if name not in active:
                    raise ValueError('unmatched end')
                result['stages'].append(dict(name=name, ms=(t-active.pop(name))/1e6))
                if phase == 'session_save_end':
                    result['savedNs'] = t
        except (ValueError, KeyError, TypeError):
            result['invalid'] += 1
    result['incomplete'] = sorted(active)
    if result['requestNs'] and result['savedNs'] and result['savedNs'] >= result['requestNs']:
        result['totalMs'] = (result['savedNs']-result['requestNs'])/1e6
    return result


def csv_rows(folder, name):
    path = folder/name
    if not path.is_file():
        return []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def camera_settings(rows):
    result={}
    for key in ['af_mode','focus_distance','requested_af_mode','requested_focus_distance','ae_mode']:
        values=[finite(row.get(key)) for row in rows]
        result[key]=dict(values=sorted({v for v in values if v is not None}),missing=sum(v is None for v in values))
    ev=[]
    for row in rows:
        steps,unit=finite(row.get('ae_compensation_steps')),finite(row.get('ae_compensation_step_ev'))
        ev.append(round(steps*unit,6) if steps is not None and unit is not None else None)
    result['actualEv']=dict(values=sorted({v for v in ev if v is not None}),missing=sum(v is None for v in ev))
    return dict(rows=len(rows),fields=result)


def audit(folder, decode=False):
    folder = Path(folder)
    meta = json.loads((folder/'session.json').read_text(encoding='utf-8-sig'))
    origin = int(meta['startedElapsedNs'])
    health = csv_rows(folder, 'health.csv')
    camera = csv_rows(folder, 'camera_timestamps.csv')
    cam_times = [(int(r['sensor_timestamp_ns'])-origin)/1e9 for r in camera]
    duration = max([0] + cam_times + [(int(e['elapsedNs'])-origin)/1e9 for e in meta.get('events', [])]
                   + [(int(r['elapsed_ns'])-origin)/1e9 for r in health])
    phone = phone_quality.summarize(folder, origin, duration)
    cones = cone_quality.summarize(folder, origin, duration)
    cones['records'] = len(cones.pop('frames'))
    frames = phone.pop('frames')
    phone['records'] = len(frames)
    phone['pipelineMs'] = stats([f['pipelineMs'] for f in frames])
    result = dict(schemaVersion=1, sessionId=meta.get('id', folder.name),
        timeBasis='seconds_since_session_startedElapsedNs', durationSeconds=duration,
        cameraCallbacks=timeline(cam_times), cameraSettings=camera_settings(camera), phone=phone, cones=cones, stop=stop_summary(folder/'stop_trace.jsonl'),
        health=dict(present=(folder/'health.csv').is_file(), rows=len(health),
            batteryTemperatureC=stats([finite(r.get('battery_temp_c')) for r in health]),
            initialBatteryTemperatureC=finite(health[0].get('battery_temp_c')) if health else None,
            batteryStart=finite(health[0].get('battery_pct')) if health else None,
            batteryEnd=finite(health[-1].get('battery_pct')) if health else None,
            thermalStates=dict(Counter(r.get('thermal_status', 'unknown') for r in health)),
            chargingStates=dict(Counter(r.get('charging', 'unknown') for r in health))), bins=[],
        video=dict(status='not_scanned', frames=None), sources=[],
        limitations=['Battery temperature is not chip temperature; correlation is not causation.',
                    'Camera callbacks are not decoded MP4 frames.',
                    'Session end is not the STOP request; absent STOP trace remains unknown.'])
    for start in range(0, math.ceil(duration), 300):
        hs = [r for r in health if start <= (int(r['elapsed_ns'])-origin)/1e9 < start+300]
        ps = [f for f in frames if start <= f['completed'] < start+300]
        result['bins'].append(dict(start=start, end=min(duration, start+300),
            temperatureC=stats([finite(r.get('battery_temp_c')) for r in hs]),
            pipelineMs=stats([f['pipelineMs'] for f in ps])))
    video = folder/'camera.mp4'
    if not video.is_file():
        result['video']['status'] = 'missing'
    elif decode:
        import av
        pts = []
        missing_pts = 0
        result['video']['status'] = 'decoding'
        try:
            with av.open(str(video)) as container:
                stream=container.streams.video[0]
                result['video']['containerMetadata']=dict(width=stream.width,height=stream.height,
                    averageRate=float(stream.average_rate) if stream.average_rate else None,
                    meaning='Container-reported rate, not configured Camera2 target or proof of continuity')
                for frame in container.decode(video=0):
                    if frame.pts is None:
                        missing_pts += 1
                    else:
                        pts.append(float(frame.pts*frame.time_base))
            result['video']['status'] = 'decoded'
        except Exception as exc:
            result['video'].update(status='decode_error', error=str(exc))
        result['video'].update(frames=len(pts)+missing_pts, missingPts=missing_pts,
                               pts=timeline(pts), timeBasis='MP4 presentation timestamps')
        # Offset is a correspondence assumption, not a proven sensor/encoder mapping.
        result['video']['estimatedSessionOffsetSeconds'] = cam_times[0]-pts[0] if cam_times and pts else None
        result['limitations'].append('MP4-to-session offset assumes first video frame matches first callback.')
    for name in ['session.json', 'camera_timestamps.csv', 'health.csv', 'perception.jsonl', 'cone-candidates.jsonl', 'perception-config.json', 'stop_trace.jsonl', 'camera.mp4']:
        path = folder/name
        if path.is_file():
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024*1024), b''):
                    digest.update(chunk)
            result['sources'].append(dict(name=name, bytes=path.stat().st_size,
                                         mtimeNs=path.stat().st_mtime_ns, sha256=digest.hexdigest()))
    return result


def cached(root, session_id):
    """Read precomputed report only; request path never hashes/decodes videos."""
    path = root/'.adas-analysis'/'quality'/(session_id+'.json')
    if not path.is_file():
        return dict(status='not_generated', report=None)
    report = json.loads(path.read_text(encoding='utf-8'))
    if report.get('sessionId') != session_id or report.get('schemaVersion') != 1:
        return dict(status='invalid', report=None)
    names = {'session.json', 'camera_timestamps.csv', 'health.csv', 'perception.jsonl', 'cone-candidates.jsonl', 'perception-config.json', 'stop_trace.jsonl', 'camera.mp4'}
    sources = report.get('sources', [])
    if {s.get('name') for s in sources} != {n for n in names if (root/session_id/n).is_file()}:
        return dict(status='stale', report=None)
    for source in sources:
        file = root/session_id/source['name']
        st = file.stat()
        if source.get('mtimeNs') != st.st_mtime_ns or source.get('bytes') != st.st_size:
            return dict(status='stale', report=None)
    return dict(status='ready', freshnessCheck='size_and_mtime_not_rehashed', report=report)


def markdown(report):
    def show(value):
        return '未知' if value is None else str(round(value, 3))
    h, v, s = report['health'], report['video'], report['stop']
    temp = h['batteryTemperatureC']
    rows = [f"# 录像质量报告：{report['sessionId']}", '',
        f"会话记录范围：{show(report['durationSeconds'])}秒。不能等同于实际录制或STOP等待时长。", '',
        '| 指标 | 结果 |', '|---|---|',
        f"| 电池最高温度 | {show(temp['max'] if temp else None)} °C |",
        f"| 电量 | {show(h['batteryStart'])} → {show(h['batteryEnd'])} % |",
        f"| 手机分析有效记录 / 错误 / 无效行 | {report['phone']['records']} / {report['phone']['errors']} / {report['phone']['invalid']} |",
        f"| 配置分析间隔 | {show(report['phone'].get('configuredIntervalMs'))} ms |",
        f"| 相机回调间隔 >200ms | {len(report['cameraCallbacks']['gaps'])} |",
        f"| MP4解码状态 / 帧数 | {v['status']} / {show(v['frames'])} |",
        f"| 实际MP4帧间隔 >200ms | {len(v['pts']['gaps']) if 'pts' in v else '未知'} |",
        f"| 服务收到STOP至保存完成 | {show(s['totalMs'])} ms |", '',
        '## 每5分钟趋势', '', '| 会话秒数 | 电池最高°C | 推理中位ms |', '|---|---|---|']
    for b in report['bins']:
        rows.append(f"| {b['start']}–{show(b['end'])} | {show(b['temperatureC']['max'] if b['temperatureC'] else None)} | {show(b['pipelineMs']['median'] if b['pipelineMs'] else None)} |")
    rows += ['', '## 解释边界', '',
        '电池温度不是芯片温度；同时变热和变慢不能单独证明热导致卡顿。', '',
        '相机回调与实际MP4分别统计。MP4时间是容器PTS；详细间隔、来源完整SHA256、STOP阶段及缺项见同名JSON。', '',
        '旧日志缺少STOP请求时刻时，停止等待为未知，不用会话尾部长度替代。解码成功不代表画面连续或识别准确。']
    return '\n'.join(rows)+'\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    parser.add_argument('--decode', action='store_true', help='Fully decode MP4; may take minutes')
    parser.add_argument('--output', required=True, type=Path, help='JSON outside raw session folder')
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(args.session.resolve()):
        parser.error('Output must be outside the raw session folder')
    result = audit(args.session, args.decode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    args.output.with_suffix('.md').write_text(markdown(result), encoding='utf-8')
    print(json.dumps(dict(session=result['sessionId'], video=result['video']['status'], output=str(args.output))))
