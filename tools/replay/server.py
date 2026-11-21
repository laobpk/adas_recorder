"""ADAS replay; loopback by default, optional LAN binding. Raw recordings stay read-only."""
import argparse
import csv
import json
import math
import mimetypes
import re
import statistics
import secrets
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
import calibration
import materials
import perception
import sign_replay
import joint_sign_replay
import merged_sign_replay
import temporal_sign_replay
import reviews
import refinement
import lane_check
import phone_quality
import cone_quality
import recording_quality
import adas_api
import session_calibration

STATIC = Path(__file__).parent


def rows(folder, name):
    path = folder / name
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield from csv.DictReader(stream)


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def envelope(points, limit=2400):
    """Retain each axis's extrema and endpoints, including time-gap boundaries."""
    if len(points) <= limit:
        return break_gaps(points)
    stride = math.ceil(len(points) / (limit / 8))
    keep = {0, len(points) - 1}
    for start in range(0, len(points), stride):
        indices = range(start, min(start + stride, len(points)))
        keep.update((indices.start, indices.stop - 1))
        for axis in (1, 2, 3):
            valid = [i for i in indices if points[i][axis] is not None]
            if valid:
                keep.add(min(valid, key=lambda i: points[i][axis]))
                keep.add(max(valid, key=lambda i: points[i][axis]))
    for i in range(1, len(points)):
        if points[i][0] - points[i - 1][0] > .5:
            keep.update((i - 1, i))
    result = [points[i] for i in sorted(keep)]
    # Gap sentinels are derived from raw timestamps, not the downsampled spacing.
    for a, b in zip(points, points[1:]):
        if b[0] - a[0] > .5:
            result.append([(a[0] + b[0]) / 2, None, None, None])
    return sorted(result, key=lambda p: p[0])


def break_gaps(points):
    result = []
    for point in points:
        if result and point[0] - result[-1][0] > .5:
            result.append([(point[0] + result[-1][0]) / 2, None, None, None])
        result.append(point)
    return result


def load_session(folder):
    meta = json.loads((folder / "session.json").read_text(encoding="utf-8-sig"))
    camera = list(rows(folder, "camera_timestamps.csv"))
    origin = int(camera[0]["sensor_timestamp_ns"]) if camera else int(meta["startedElapsedNs"])
    def seconds(value):
        return (int(value) - origin) / 1e9
    times = [seconds(r["sensor_timestamp_ns"]) for r in camera]
    intervals = [b - a for a, b in zip(times, times[1:])]
    typical = statistics.median(intervals) if intervals else 0
    gaps = []
    def add_gaps(label, ts, threshold):
        for a, b in zip(ts, ts[1:]):
            if b - a > threshold:
                gaps.append({"type": label, "start": a, "end": b, "seconds": b - a})
    add_gaps("相机回调间隔", times, max(.2, typical * 3))
    gps = [[seconds(r["location_elapsed_ns"] or r["elapsed_ns"]),
            number(r["lat"]), number(r["lon"]), number(r["speed_mps"]),
            number(r["accuracy_m"])] for r in rows(folder, "gps.csv")]
    gps.sort(key=lambda p: p[0])
    health = [[seconds(r["elapsed_ns"]), number(r["battery_temp_c"]),
               number(r["battery_pct"]), number(r["thermal_status"]),
               r.get("interactive"), r.get("wake_lock_held")]
              for r in rows(folder, "health.csv")]
    health.sort(key=lambda p: p[0])
    imu = {"accel": [], "gyro": []}
    for r in rows(folder, "imu.csv"):
        if r["type"] in imu:
            imu[r["type"]].append([seconds(r["sensor_timestamp_ns"])] +
                                   [number(r[k]) for k in ("x", "y", "z")])
    for values in imu.values():
        values.sort(key=lambda p: p[0])
    events = [{"time": seconds(e["elapsedNs"]), "type": e["type"],
               "message": e.get("message", "")} for e in meta.get("events", [])]
    duration = max([0] + times[-1:] + [p[-1][0] for p in [gps, health, *imu.values()] if p] +
                   [e["time"] for e in events])
    add_gaps("GPS", [p[0] for p in gps], 3)
    add_gaps("温度采样", [p[0] for p in health], 3)
    for label, points in imu.items():
        add_gaps(label, [p[0] for p in points], .5)
    if not gps and duration > 3:
        gaps.append({"type": "GPS 无数据", "start": 0, "end": duration, "seconds": duration})
    elif gps:
        if gps[0][0] > 3:
            gaps.append({"type": "GPS 首次定位前", "start": 0, "end": gps[0][0], "seconds": gps[0][0]})
        if duration - gps[-1][0] > 3:
            gaps.append({"type": "GPS 尾部无更新", "start": gps[-1][0], "end": duration,
                         "seconds": duration - gps[-1][0]})
    return {"id": folder.name, "profile": meta.get("vehicleProfile"),
            "wallStartMs": int(meta["startedWallMs"]) + (origin - int(meta["startedElapsedNs"])) / 1e6,
            "duration": duration, "hasVideo": (folder / "camera.mp4").is_file(),
            "frames": len(camera), "nominalFps": 1 / typical if typical else None,
            "gps": gps, "health": health,
            "phoneQuality": phone_quality.summarize(folder, origin, duration),
            "coneQuality": cone_quality.summarize(folder, origin, duration),
            "imu": {k: envelope(v) for k, v in imu.items()},
            "imuCounts": {k: len(v) for k, v in imu.items()},
            "gaps": sorted(gaps, key=lambda g: g["start"]), "events": events}


def byte_range(header, size):
    if not header:
        return 0, size - 1, False
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
    if not match or not any(match.groups()) or not size:
        raise ValueError("Unsupported range")
    left, right = match.groups()
    if left:
        start, end = int(left), min(int(right), size - 1) if right else size - 1
    else:
        start, end = max(0, size - int(right)), size - 1
    if start > end or start >= size:
        raise ValueError("Unsatisfiable range")
    return start, end, True


def make_server(root, port, host='127.0.0.1'):
    import annotations
    request_token = secrets.token_urlsafe(32)
    def sessions():
        return {p.name: p for p in root.iterdir() if p.is_dir() and not p.is_symlink()
                and (p / "session.json").is_file()}

    @lru_cache(maxsize=8)
    def cached(name, signature):
        return load_session(sessions()[name])

    class Handler(BaseHTTPRequestHandler):
        def valid_host(self):
            local = self.connection.getsockname()[0]
            allowed = {f'{local}:{self.server.server_port}'}
            if local == '127.0.0.1':
                allowed.add(f'localhost:{self.server.server_port}')
            return self.headers.get('Host') in allowed

        def same_site_origin(self):
            """Reject other sites, but accept local pages whose Origin omits or differs in port.

            Some local browsers/proxies send Origin: http://127.0.0.1 with no port even
            though the page is served from http://127.0.0.1:<port>. The host name must
            still match the request Host, so a page on another site stays rejected.
            """
            origin = self.headers.get('Origin')
            if origin is None:
                return True
            try:
                parsed = urlsplit(origin)
                port = parsed.port
            except ValueError:
                return False
            if parsed.scheme != 'http' or not parsed.hostname:
                return False
            host = self.headers.get('Host', '')
            try:
                hostname = urlsplit('//' + host).hostname
            except ValueError:
                return False
            return parsed.hostname == hostname and port in (None, self.server.server_port)

        def do_POST(self):
            expected = self.headers.get('Host')
            if (not self.valid_host() or
                (not self.same_site_origin() and
                 not secrets.compare_digest(self.headers.get('X-Replay-Token',''), request_token)) or
                self.headers.get('Content-Type', '').split(';')[0] != 'application/json'):
                self.log_message('POST rejected: host=%r origin=%r content-type=%r', expected, self.headers.get('Origin'), self.headers.get('Content-Type'))
                self.json({'error':'请求来源校验失败，请刷新回放页面后重试；仍失败请使用普通浏览器打开本机地址。'}, status=403)
                return
            parts = unquote(urlsplit(self.path).path).strip('/').split('/')
            query = parse_qs(urlsplit(self.path).query)
            dataset = (query.get('set') or [annotations.DEFAULT])[0]
            lane_run = (query.get('run') or ['corridor-v2'])[0]
            if (len(parts) != 3 or parts[0] != 'api' or
                parts[1] not in ('installations', 'materials', 'intrinsics', 'perception', 'reviews',
                                 'annotations', 'lane-check', 'calibration')):
                self.send_error(404)
                return
            if parts[1] != 'lane-check' and parts[2] not in sessions():
                self.send_error(404)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                limit = 12 * 1024 * 1024 if parts[1] == 'materials' else 16384
                if not 0 < length <= limit:
                    raise ValueError('Request body exceeds limit or is empty')
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError('请求必须是JSON对象')
                if parts[1] == 'lane-check':
                    result = lane_check.save(root, lane_run, dict(payload, id=parts[2]))
                elif parts[1] == 'calibration':
                    result = session_calibration.save(root, parts[2], payload)
                elif parts[1] == 'annotations':
                    result = annotations.save(root, parts[2], payload, dataset)
                elif parts[1] == 'reviews':
                    result = reviews.save(root, parts[2], payload)
                elif parts[1] == 'perception':
                    if payload.get('action') == 'refine':
                        result = refinement.create(root, parts[2], payload)
                    else:
                        result = (perception.cancel(root, parts[2], payload.get('id'))
                                  if payload.get('action') == 'cancel' else perception.start(root, parts[2], payload))
                elif parts[1] == 'materials':
                    result = materials.upload(root, parts[2], payload)
                elif parts[1] == 'intrinsics':
                    result = materials.start_solve(root, parts[2], payload)
                else:
                    result = calibration.save(root, parts[2], payload, load_session(sessions()[parts[2]]))
                self.json(result)
            except (ValueError, TypeError, KeyError) as error:
                self.json({'error': str(error)}, status=422)
            except ImportError:
                self.json({'error': '缺少运行依赖，请使用项目 .venv 并安装对应 requirements'}, status=503)
            except OSError:
                self.json({'error': 'Unable to save local installation record'}, status=500)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if not self.valid_host():
                self.send_error(403)
                return
            try:
                self.respond()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except (ValueError, KeyError, OSError) as exc:
                self.json({'error': 'Invalid session data: ' + str(exc)}, status=422)

        def respond(self):
            path = unquote(urlsplit(self.path).path)
            if path == '/fcw-shadow/':
                return self.file(STATIC / 'shadow_warning.html')
            for prefix, folder in (('/commute-review/', '20261106_commute'), ('/ldw/', '20261107_ldw_shadow'),
                                   ('/ldw-state/', '20261108_ldw_state'), ('/run-demo/', '20261111_run_demo'),
                                   ('/hud/', '20261111_hud'),
                                   ('/fcw-shadow/', '20261121_fcw_review/shadow-two-level')):
                if not path.startswith(prefix):
                    continue
                relative = (path[len(prefix):].strip('/') or 'index.html')
                base = (STATIC.resolve().parents[1] / 'reports' / folder).resolve()
                parts = relative.split('/')
                if any(part in ('', '.', '..') for part in parts) or '\\' in relative or ':' in relative:
                    return self.send_error(404)
                asset = (base / relative).resolve()
                if asset.is_dir():
                    asset = (asset / 'index.html').resolve()
                if (asset.is_relative_to(base) and asset.is_file()
                        and asset.suffix.lower() in ('.html', '.jpg', '.png', '.json', '.md')):
                    return self.file(asset)
                return self.send_error(404)
            if path == '/api/health':
                return self.json(dict(service='adas-replay',healthSchema=1,status='ok',
                                      dataRootAvailable=root.is_dir()))
            if path == '/api/request-token':
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                self.wfile.write(json.dumps({'token':request_token}).encode())
                return
            if path == '/api/annotations':
                query = parse_qs(urlsplit(self.path).query)
                return self.json(annotations.read(root, (query.get('set') or [annotations.DEFAULT])[0]))
            if path.startswith('/annotation-image/'):
                query = parse_qs(urlsplit(self.path).query)
                return self.file(annotations.asset(root, path.split('/')[-1],
                                                   (query.get('set') or [annotations.DEFAULT])[0]))
            if path == '/api/lane-check':
                query = parse_qs(urlsplit(self.path).query)
                return self.json(lane_check.read(root, (query.get('run') or ['corridor-v2'])[0]))
            if path.startswith('/lane-check-image/'):
                query = parse_qs(urlsplit(self.path).query)
                return self.file(lane_check.asset(root, (query.get('run') or ['corridor-v2'])[0],
                                                  path.split('/')[-1]))
            if path in ('/annotate.html', '/annotate.js', '/annotate.css', '/lane-check.html', '/lane-check.js',
                        '/adas.html', '/adas/'):
                return self.file(STATIC / ('adas.html' if path.startswith('/adas') else path[1:]))
            if path == '/api/calibration/sessions':
                result = []
                for name, folder in sorted(sessions().items(), reverse=True):
                    if not (folder / 'camera.mp4').is_file():
                        continue
                    applied = session_calibration.calibration_path(root, name).is_file()
                    result.append({'id': name, 'calibration': applied})
                return self.json(result)
            if path == '/api/calibration/frame':
                query = parse_qs(urlsplit(self.path).query)
                data = session_calibration.frame_jpeg(root, (query.get('session') or [''])[0],
                                                      (query.get('time') or ['0'])[0])
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path == '/api/adas/frame':
                query = parse_qs(urlsplit(self.path).query)
                try:
                    return self.json(adas_api.frame((query.get('session') or [''])[0],
                                                    (query.get('time') or ['0'])[0], root=root,
                                                    cone_supplement=query.get('coneCrop') == ['1']))
                except ValueError as error:
                    return self.json({'error': str(error)}, 400)
            if path == '/calibrate.html':
                return self.file(STATIC / 'calibrate.html')
            if path == "/api/sessions":
                result = []
                for name, folder in sorted(sessions().items(), reverse=True):
                    try:
                        meta = json.loads((folder / "session.json").read_text(encoding="utf-8-sig"))
                        result.append({"id": name, "profile": meta.get("vehicleProfile"),
                                       "status": meta.get("status", "unknown")})
                    except (ValueError, OSError):
                        continue
                return self.json(result)
            parts = path.strip("/").split("/")
            if len(parts)==3 and parts[:2]==['api','recording-quality'] and parts[2] in sessions():
                return self.json(recording_quality.cached(root, parts[2]))
            if len(parts)==3 and parts[:2]==['api','sign-evidence'] and parts[2] in sessions():
                return self.json(sign_replay.read(root,parts[2]))
            if len(parts)==3 and parts[:2]==['api','joint-sign-evidence'] and parts[2] in sessions():
                return self.json(joint_sign_replay.read(root,parts[2]))
            if len(parts)==3 and parts[:2]==['api','merged-sign-evidence'] and parts[2] in sessions():
                return self.json(merged_sign_replay.read(root,parts[2]))
            if len(parts)==3 and parts[:2]==['api','temporal-sign-evidence'] and parts[2] in sessions():
                return self.json(temporal_sign_replay.read(root,parts[2]))
            if path == '/signs.js':
                return self.file(STATIC/'signs.js')
            if len(parts) == 3 and parts[:2] == ['api', 'reviews'] and parts[2] in sessions():
                return self.json(reviews.listing(root, parts[2]))
            if (len(parts) == 3 and parts[0] == 'review-image' and parts[1] in sessions()
                and parts[2].endswith('.png') and perception.is_uuid(parts[2][:-4])):
                asset = reviews.directory(root, parts[1]) / parts[2]
                if asset.is_file() and asset.with_suffix('.json').is_file():
                    return self.file(asset)
            if len(parts) in (3, 4) and parts[:2] == ['api', 'perception'] and parts[2] in sessions():
                return self.json(perception.listing(root, parts[2]) if len(parts) == 3
                                 else perception.read_result(root, parts[2], parts[3]))
            if len(parts) == 3 and parts[:2] == ['api', 'materials'] and parts[2] in sessions():
                return self.json(materials.listing(root, parts[2]))
            if (len(parts) == 3 and parts[0] == 'media' and parts[1] in sessions()
                and re.fullmatch(r'[0-9a-f-]{36}\.png', parts[2])):
                asset = materials.directory(root, parts[1]) / parts[2]
                if asset.is_file():
                    return self.file(asset)
            if len(parts) == 3 and parts[:2] == ['api', 'installations'] and parts[2] in sessions():
                return self.json(calibration.history(root, parts[2]))
            if len(parts) == 3 and parts[:2] == ["api", "sessions"]:
                folder = sessions().get(parts[2])
                if folder:
                    signature = tuple((p.name, p.stat().st_size, p.stat().st_mtime_ns)
                                      for p in sorted(folder.iterdir()) if p.suffix in (".csv", ".json"))
                    return self.json(cached(parts[2], signature))
            if len(parts) == 2 and parts[0] == "video":
                folder = sessions().get(parts[1])
                if folder and (folder / "camera.mp4").is_file():
                    return self.file(folder / "camera.mp4")
            if path in ("/", "/app.js", "/cone-replay.js", "/style.css", "/installation.js", "/materials.js", "/perception.js", "/perception.css", "/reviews.js", "/reviews.css", "/checkerboard.html"):
                return self.file(STATIC / ("index.html" if path == "/" else path[1:]))
            self.send_error(404)

        def json(self, value, status=200):
            data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def file(self, path):
            size = path.stat().st_size
            try:
                start, end, partial = byte_range(self.headers.get("Range"), size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            with path.open("rb") as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(262144, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default='127.0.0.1', help='Use 0.0.0.0 for LAN access (no authentication)')
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error('Data root does not exist: '+str(args.root))
    try:
        server = make_server(args.root.resolve(), args.port, args.host)
    except OSError as error:
        parser.error(f'Cannot listen on {args.host}:{args.port}: {error}. Run check_service.py to inspect; do not kill an unknown port owner.')
    print(f"ADAS Replay listening on {args.host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
