"""Local installation photos, checkerboard images and candidate intrinsics."""
import base64
import hashlib
import io
import json
import math
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import calibration

POOL = ThreadPoolExecutor(max_workers=1)
LOCK = threading.Lock()
ACTIVE = {}
MAX_BYTES = 8 * 1024 * 1024


def directory(root, session):
    return root / '.adas-analysis' / 'materials' / session


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2), encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def listing(root, session):
    path = directory(root, session)
    files = [json.loads(p.read_text(encoding='utf-8')) for p in path.glob('*.json')]
    runs = [json.loads(p.read_text(encoding='utf-8')) for p in (path / 'runs').glob('*.json')]
    with LOCK:
        runs += [dict(value) for value in ACTIVE.values()
                 if value['sessionId'] == session and value['root'] == str(root)]
    for run in runs:
        run.pop('root', None)
    return {'images': sorted(files, key=lambda r: r['createdAt'], reverse=True),
            'runs': sorted(runs, key=lambda r: r['createdAt'], reverse=True)}


def upload(root, session, payload):
    from PIL import Image, ImageOps, UnidentifiedImageError
    revision = next((r for r in calibration.history(root, session)
                     if r['id'] == payload.get('revisionId')), None)
    if not revision:
        raise ValueError('请先保存并选择安装档案版本')
    kind = payload.get('kind')
    if kind not in ('mount', 'board'):
        raise ValueError('素材类别无效')
    encoded = payload.get('base64')
    if not isinstance(encoded, str) or len(encoded) > (MAX_BYTES * 4 // 3 + 8):
        raise ValueError('单张图片不能超过8 MB')
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > MAX_BYTES:
            raise ValueError('图片大小无效')
        with Image.open(io.BytesIO(raw)) as original:
            if original.format not in ('JPEG', 'PNG') or original.width * original.height > 12_000_000:
                raise ValueError('仅支持JPEG/PNG，最多1200万像素')
            if getattr(original, 'n_frames', 1) != 1:
                raise ValueError('不支持动画图片')
            # Intrinsics use raw pixel axes: never silently rotate a calibration image.
            if kind == 'board' and original.getexif().get(274, 1) != 1:
                raise ValueError('标定图片含旋转标记，请使用录制视频原始帧')
            picture = (ImageOps.exif_transpose(original) if kind == 'mount' else original).convert('RGB')
            picture.load()
            width, height = picture.size
            if min(width, height) < 100:
                raise ValueError('图片分辨率过低')
            pixels_hash = hashlib.sha256(picture.tobytes() + str(picture.size).encode()).hexdigest()
            buffer = io.BytesIO()
            picture.save(buffer, format='PNG')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError('无法解码图片') from exc
    with LOCK:
        path = directory(root, session)
        existing = [json.loads(p.read_text(encoding='utf-8')) for p in path.glob('*.json')]
        if any(r['pixelSha256'] == pixels_hash and r['kind'] == kind and
               r['revisionId'] == revision['id'] for r in existing):
            raise ValueError('该版本已包含相同图片')
        if sum(r['kind'] == kind and r['revisionId'] == revision['id'] for r in existing) >= 60:
            raise ValueError('每个版本每类最多60张图片')
        identifier = str(uuid.uuid4())
        record = {'id': identifier, 'createdAt': datetime.now(timezone.utc).isoformat(),
                  'revisionId': revision['id'], 'kind': kind, 'width': width, 'height': height,
                  'name': str(payload.get('name', 'image'))[:160],
                  'sha256': hashlib.sha256(raw).hexdigest(), 'pixelSha256': pixels_hash,
                  'file': identifier + '.png', 'originalFile': identifier + '.source'}
        path.mkdir(parents=True, exist_ok=True)
        (path / record['originalFile']).write_bytes(raw)
        (path / record['file']).write_bytes(buffer.getvalue())
        write_json(path / (identifier + '.json'), record)
    return record


def solve_points(points, image_size, columns, rows, square_mm):
    """Hold out every fifth view; output is never a certified calibration."""
    import cv2
    import numpy as np
    if len(points) < 12:
        raise ValueError('至少需要12张成功检测且不同姿态的棋盘格图片')
    board = np.zeros((columns * rows, 3), np.float32)
    board[:, :2] = np.mgrid[0:columns, 0:rows].T.reshape(-1, 2) * (square_mm / 1000)
    held = [i for i in range(len(points)) if i % 5 == 0]
    train = [i for i in range(len(points)) if i not in held]
    result = cv2.calibrateCameraExtended([board for _ in train], [points[i] for i in train],
                                          image_size, None, None)
    rms, matrix, distortion, rotations, translations, deviations, _, errors = result
    arrays = [matrix, distortion, deviations, errors]
    if not math.isfinite(rms) or any(not np.isfinite(a).all() for a in arrays):
        raise ValueError('求解结果非有限值，请补充不同姿态素材')
    hold_errors = []
    for index in held:
        success, rvec, tvec = cv2.solvePnP(board, points[index], matrix, distortion)
        if not success:
            raise ValueError('独立验证姿态求解失败')
        projected, _ = cv2.projectPoints(board, rvec, tvec, matrix, distortion)
        hold_errors.append(float(np.sqrt(np.mean(np.sum((projected - points[index]) ** 2, axis=2)))))
    width, height = image_size
    all_points = np.concatenate(points).reshape(-1, 2)
    hull_fraction = cv2.contourArea(cv2.convexHull(all_points)) / (width * height)
    cells = {(min(2, max(0, int(p[:, 0, 0].mean() / width * 3))),
              min(2, max(0, int(p[:, 0, 1].mean() / height * 3)))) for p in points}
    normals = np.array([cv2.Rodrigues(r)[0][:, 2] for r in rotations])
    tilt_span = float(np.max(np.arccos(np.clip(normals @ normals.T, -1, 1))) * 180 / math.pi)
    warnings = []
    if rms > 1 or max(hold_errors) > 1.5:
        warnings.append('重投影误差偏大')
    if hull_fraction < .3 or len(cells) < 4:
        warnings.append('画面覆盖不足')
    if tilt_span < 15:
        warnings.append('棋盘倾斜姿态变化不足')
    if not (.2 * width < matrix[0, 0] < 5 * width and .2 * height < matrix[1, 1] < 5 * height
            and 0 < matrix[0, 2] < width and 0 < matrix[1, 2] < height):
        warnings.append('内参合理性检查未通过')
    return {'status': 'needs_more_data' if warnings else 'candidate', 'cameraMatrix': matrix.tolist(),
            'distortionCoefficients': distortion.ravel().tolist(), 'model': 'opencv_pinhole_5',
            'imageSize': list(image_size), 'rmsPx': float(rms),
            'trainingIndices': train, 'holdoutIndices': held,
            'trainingErrorsPx': errors.ravel().tolist(), 'holdoutErrorsPx': hold_errors,
            'intrinsicStdDeviations': deviations.ravel().tolist(),
            'coverageFraction': hull_fraction, 'centroidGridCells': len(cells),
            'tiltSpanDegrees': tilt_span, 'warnings': warnings,
            'calibrationStatus': 'uncalibrated', 'extrinsicsValidated': False}


def start_solve(root, session, payload):
    revision = next((r for r in calibration.history(root, session)
                     if r['id'] == payload.get('revisionId')), None)
    if not revision:
        raise ValueError('请先选择已保存的安装档案版本')
    columns, rows, square = payload.get('columns'), payload.get('rows'), payload.get('squareMm')
    if (type(columns) is not int or type(rows) is not int or not 3 <= columns <= 20 or
        not 3 <= rows <= 20 or type(square) not in (int, float) or
        not math.isfinite(square) or not 1 <= square <= 200):
        raise ValueError('棋盘内角点数应为3–20，实测格边长应为1–200 mm')
    if payload.get('pipelineConfirmed') is not True:
        raise ValueError('需要确认素材使用相同镜头、分辨率和裁剪配置')
    camera_label = payload.get('cameraLabel')
    if not isinstance(camera_label, str) or not 1 <= len(camera_label.strip()) <= 160:
        raise ValueError('请记录镜头与拍摄配置')
    images = [r for r in listing(root, session)['images']
              if r['revisionId'] == revision['id'] and r['kind'] == 'board']
    if len(images) < 12:
        raise ValueError('至少上传12张不同的棋盘格图片')
    if len({(r['width'], r['height']) for r in images}) != 1:
        raise ValueError('标定图片分辨率不一致，请为不同配置建立独立安装版本')
    identifier = str(uuid.uuid4())
    job = {'id': identifier, 'sessionId': session, 'root': str(root),
           'revisionId': revision['id'], 'createdAt': datetime.now(timezone.utc).isoformat(),
           'status': 'running', 'cameraLabel': camera_label.strip(), 'pipelineConfirmed': True,
           'board': {'columns': columns, 'rows': rows, 'squareMm': square},
           'sourceProfile': revision, 'opencvVersion': None}
    with LOCK:
        if ACTIVE:
            raise ValueError('已有标定任务运行，请等待结束')
        ACTIVE[identifier] = job
    POOL.submit(run_solve, root, session, dict(job), images)
    return {k: v for k, v in job.items() if k != 'root'}


def run_solve(root, session, job, images):
    try:
        import cv2
        import numpy as np
        cv2.setNumThreads(2)
        job['opencvVersion'] = cv2.__version__
        board = job['board']
        points, accepted, rejected = [], [], []
        for record in images:
            raw = np.fromfile(directory(root, session) / record['file'], dtype=np.uint8)
            image = cv2.imdecode(raw, cv2.IMREAD_GRAYSCALE)
            if image is None:
                rejected.append({'id': record['id'], 'reason': 'decode_failed'})
                continue
            found, corners = cv2.findChessboardCornersSB(image, (board['columns'], board['rows']),
                                                        flags=cv2.CALIB_CB_NORMALIZE_IMAGE)
            if not found:
                rejected.append({'id': record['id'], 'reason': 'board_not_found'})
                continue
            # Reject repeated poses even when file encoding or lighting differs.
            if any(min(float(np.sqrt(np.mean((corners - old) ** 2))),
                       float(np.sqrt(np.mean((corners[::-1] - old) ** 2)))) < 3 for old in points):
                rejected.append({'id': record['id'], 'reason': 'near_duplicate_pose'})
                continue
            points.append(corners)
            accepted.append(record)
        job['acceptedImages'] = accepted
        job['rejectedImages'] = rejected
        if len(points) < 12:
            job.update(status='needs_more_data', warnings=[f'有效不同姿态仅{len(points)}张，至少12张'],
                       calibrationStatus='uncalibrated')
        else:
            job.update(solve_points(points, (images[0]['width'], images[0]['height']),
                                    board['columns'], board['rows'], board['squareMm']))
    except Exception as error:
        job.update(status='failed', error=str(error), calibrationStatus='uncalibrated')
    finally:
        job.pop('root', None)
        try:
            write_json(directory(root, session) / 'runs' / (job['id'] + '.json'), job)
        finally:
            with LOCK:
                ACTIVE.pop(job['id'], None)
