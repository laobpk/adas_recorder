"""Offline image-space predictions. No metric geometry or vehicle control."""
import hashlib
import json
import math
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

MODELS = Path(__file__).parent / 'models'
CLASSES = {0: '行人', 1: '自行车', 2: '汽车', 3: '摩托车', 5: '公交车',
           6: '列车', 7: '卡车', 9: '交通灯', 11: '停车标志'}
LOCK = threading.Lock()
POOL = ThreadPoolExecutor(max_workers=1)
ACTIVE = {}
ENGINE = None
COMBINED_ENGINE = None


def output_dir(root, session):
    return root / '.adas-analysis' / 'perception' / session


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def signature(folder):
    video = (folder / 'camera.mp4').stat()
    return {'videoBytes': video.st_size, 'videoMtimeNs': video.st_mtime_ns,
            'metadataSha256': hashlib.sha256((folder / 'session.json').read_bytes()).hexdigest()}


def validate(payload):
    def numeric(key, default, lo, hi):
        value = payload.get(key, default)
        if type(value) not in (float, int) or not math.isfinite(value) or not lo <= value <= hi:
            raise ValueError(f'{key} 超出允许范围 [{lo}, {hi}]')
        return float(value)
    params = {'start': numeric('start', 0, 0, 86400), 'seconds': numeric('seconds', 30, 1, 60),
              'fps': numeric('fps', 5, 1, 15), 'threshold': numeric('threshold', .35, .1, .9),
              'roiTop': numeric('roiTop', .35, 0, .8), 'roiBottom': numeric('roiBottom', .88, .2, 1)}
    if params['roiBottom'] - params['roiTop'] < .1:
        raise ValueError('车道线区域下界至少比上界低10%')
    return params


def letterbox(rgb, centered):
    import cv2
    import numpy as np
    height, width = rgb.shape[:2]
    scale = min(640 / width, 640 / height)
    w, h = (round(width * scale), round(height * scale)) if centered else (int(width * scale), int(height * scale))
    left, top = ((640-w)//2, (640-h)//2) if centered else (0, 0)
    canvas = np.full((640, 640, 3), 114, dtype=np.float32)
    canvas[top:top+h, left:left+w] = cv2.resize(rgb, (w, h),
        interpolation=cv2.INTER_AREA if centered else cv2.INTER_LINEAR)
    return canvas, (scale, left, top, w, h)


def normalized_boxes(raw, scores, class_ids, image_size, transform, threshold):
    import cv2
    import numpy as np
    width, height = image_size
    scale, left, top, _, _ = transform
    selected = np.isin(class_ids, list(CLASSES)) & (scores >= threshold)
    boxes, scores, class_ids = raw[selected].copy(), scores[selected], class_ids[selected]
    if not len(boxes):
        return []
    boxes[:, :2] -= boxes[:, 2:4] / 2
    keep = cv2.dnn.NMSBoxesBatched(boxes.tolist(), scores.tolist(), class_ids.tolist(), threshold, .45)
    detections = []
    for i in np.asarray(keep).reshape(-1):
        x, y, w, h = boxes[i]
        x1, y1 = max(0., (x-left)/scale/width), max(0., (y-top)/scale/height)
        x2, y2 = min(1., (x+w-left)/scale/width), min(1., (y+h-top)/scale/height)
        if x2 <= x1 or y2 <= y1:
            continue
        detections.append({'classId': int(class_ids[i]), 'label': CLASSES[int(class_ids[i])],
                           'score': round(float(scores[i]), 4),
                           'box': [round(float(v), 6) for v in (x1, y1, x2, y2)]})
    return detections[:100]


def lane_polygons(segmentation, transform, roi_top, roi_bottom):
    import cv2
    import numpy as np
    _, left, top, w, h = transform
    scores = segmentation[0, :, top:top+h, left:left+w]
    mask = (scores[1] > scores[0]).astype(np.uint8)
    mask[:int(h*roi_top)] = 0
    mask[int(h*roi_bottom):] = 0
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    polygons = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:40]:
        if cv2.contourArea(contour) < 4:
            continue
        points = cv2.approxPolyDP(contour, .8, True).reshape(-1, 2)
        if len(points) < 3:
            continue
        polygons.append([[round(float(x)/w, 6), round(float(y)/h, 6)] for x, y in points[::max(1, math.ceil(len(points)/160))]])
    return polygons, float(mask.mean())


class Engine:
    def __init__(self):
        import numpy as np
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.lanes = ort.InferenceSession(str(MODELS/'yolop-640.onnx'), options, providers=['CPUExecutionProvider'])
        self.objects = ort.InferenceSession(str(MODELS/'yolox.onnx'), options, providers=['CPUExecutionProvider'])
        self.model_info = {name: hashlib.sha256((MODELS/name).read_bytes()).hexdigest()
                           for name in ('yolop-640.onnx', 'yolox.onnx')}
        grids, strides = [], []
        for stride in (8, 16, 32):
            yy, xx = np.meshgrid(np.arange(640//stride), np.arange(640//stride), indexing='ij')
            grid = np.stack([xx, yy], axis=-1).reshape(-1, 2)
            grids.append(grid)
            strides.append(np.full((len(grid), 1), stride))
        self.grid, self.strides = np.concatenate(grids), np.concatenate(strides)

    def infer(self, rgb, params):
        import numpy as np
        lane_input, lane_transform = letterbox(rgb, True)
        lane_input = (lane_input/255 - np.array([.485, .456, .406], dtype=np.float32)) / np.array([.229, .224, .225], dtype=np.float32)
        lane_result = self.lanes.run(['lane_line_seg'], {self.lanes.get_inputs()[0].name: lane_input.transpose(2, 0, 1)[None]})[0]
        polygons, coverage = lane_polygons(lane_result, lane_transform, params['roiTop'], params['roiBottom'])
        detections = self.infer_objects(rgb, params['threshold'])
        return {'objects': detections, 'lanes': polygons, 'lanePixelFraction': round(coverage, 6)}

    def infer_objects(self, rgb, threshold):
        import numpy as np
        object_input, object_transform = letterbox(rgb, False)
        raw = self.objects.run(None, {self.objects.get_inputs()[0].name: object_input.transpose(2, 0, 1)[None]})[0][0]
        if raw.shape != (8400, 85):
            raise ValueError(f'Unexpected YOLOX output: {raw.shape}')
        boxes = raw[:, :4].copy()
        boxes[:, :2] = (boxes[:, :2] + self.grid) * self.strides
        boxes[:, 2:] = np.exp(np.clip(boxes[:, 2:], -20, 20)) * self.strides
        class_ids = np.argmax(raw[:, 5:], axis=1)
        scores = raw[:, 4] * np.max(raw[:, 5:], axis=1)
        return normalized_boxes(boxes, scores, class_ids, (rgb.shape[1], rgb.shape[0]), object_transform, threshold)


def listing(root, session):
    runs = []
    with LOCK:
        active_ids = set(ACTIVE)
    for path in output_dir(root, session).glob('*.meta.json'):
        record = json.loads(path.read_text(encoding='utf-8'))
        if record['status'] in ('running', 'queued') and record['id'] not in active_ids:
            record['status'] = 'interrupted'
        runs.append(record)
    return sorted(runs, key=lambda r: r['createdAt'], reverse=True)


def read_result(root, session, identifier):
    if not is_uuid(identifier):
        raise ValueError('无效结果ID')
    path = output_dir(root, session) / (identifier+'.json')
    if not path.is_file():
        raise ValueError('结果尚未生成')
    result = json.loads(path.read_text(encoding='utf-8'))
    if result['sourceSignature'] != signature(root/session):
        raise ValueError('原始录制已变化，请重新分析')
    return result


def is_uuid(value):
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        return False


def start(root, session, payload):
    import av
    pipeline=payload.get('pipeline','standard')
    if pipeline not in ('standard','combined'):raise ValueError('无效分析模式')
    params = validate(payload)
    folder = root / session
    if not (folder/'camera.mp4').is_file():
        raise ValueError('此会话没有视频')
    if not all((MODELS/name).is_file() for name in ('yolop-640.onnx', 'yolox.onnx')):
        raise ValueError('缺少感知模型，请先安装模型文件')
    with av.open(str(folder/'camera.mp4')) as container:
        stream = container.streams.video[0]
        duration = float(stream.duration*stream.time_base) if stream.duration else float(container.duration/av.time_base)
        if params['start'] >= duration:
            raise ValueError('起始时间超出视频长度')
        params['seconds'] = min(params['seconds'], duration-params['start'])
    identifier = str(uuid.uuid4())
    job = {'id': identifier, 'sessionId': session, 'createdAt': datetime.now(timezone.utc).isoformat(),
           'status': 'queued', 'params': params, 'processedFrames': 0, 'progress': 0,
           'sourceSignature': signature(folder), 'model': 'YOLOP-640 + YOLOX OpenCV Zoo',
           'coordinateSpace': 'normalized_image', 'calibrationRequired': False}
    job['pipeline']=pipeline
    if pipeline=='combined':
        job.update(displayName='统一组合分析（实验）',model='Shared YOLOP vehicles/lanes/road + YOLOX nonvehicles',
            roadContextPolicy={'version':'shared-road-v1','fillRule':'evenodd'},
            attentionPolicy={'version':2,'maxAgeSeconds':.3,'selection':'past_only'},
            analysisCoverage={'vehicles':'requested_samples','lanes':'requested_samples','road':'requested_samples',
                              'signs':'not_run; replay registered windows only','trafficLightState':'not_run'})
    with LOCK:
        if ACTIVE:
            raise ValueError('已有感知任务运行，请等待或取消当前任务')
        stop = threading.Event()
        ACTIVE[identifier] = (str(root), session, stop)
        try:
            write_json(output_dir(root, session)/(identifier+'.meta.json'), job)
            POOL.submit(run, root, session, job, stop)
        except Exception:
            ACTIVE.pop(identifier, None)
            raise
    return job


def cancel(root, session, identifier):
    if not is_uuid(identifier):
        raise ValueError('无效任务ID')
    with LOCK:
        current = ACTIVE.get(identifier)
        if not current or current[:2] != (str(root), session):
            raise ValueError('任务已结束或不属于当前会话')
        current[2].set()
    return {'status': 'cancelling'}


def run(root, session, job, stop):
    global ENGINE,COMBINED_ENGINE
    folder = root/session
    path = output_dir(root, session)
    params = job['params']
    frames = []
    begun = time.monotonic()
    inference_ms=[]
    try:
        import av
        init_start=time.monotonic()
        if job.get('pipeline')=='combined':
            if COMBINED_ENGINE is None:
                from shared_perception import CombinedEngine
                COMBINED_ENGINE=CombinedEngine()
            engine=COMBINED_ENGINE
        else:
            if ENGINE is None:ENGINE=Engine()
            engine=ENGINE
        job.update(status='running', modelSha256=engine.model_info,engineReadySeconds=time.monotonic()-init_start)
        write_json(path/(job['id']+'.meta.json'), job)
        with av.open(str(folder/'camera.mp4')) as container:
            stream = container.streams.video[0]
            zero = float((stream.start_time or 0)*stream.time_base)
            container.seek(int((params['start']+zero)/stream.time_base), stream=stream, backward=True)
            index = 0
            end = params['start']+params['seconds']
            for frame in container.decode(video=0):
                if stop.is_set():
                    break
                if frame.pts is None:
                    continue
                t = float(frame.pts*frame.time_base)-zero
                if t >= end:
                    break
                if t+1e-5 < params['start']+index/params['fps']:
                    continue
                sample_start=time.monotonic()
                prediction = engine.infer(frame.to_ndarray(format='rgb24'), params)
                prediction.update(time=t)
                if job.get('pipeline')=='combined':
                    from attention_evidence import describe
                    mask=prediction.pop('_roadMask')
                    prediction['attentionEvidence']=describe(dict(status='observed',sourceTime=t,frame=prediction),dict(time=t,data=mask))
                inference_ms.append((time.monotonic()-sample_start)*1000)
                frames.append(prediction)
                index = max(index+1, math.floor((t-params['start'])*params['fps'])+1)
                job.update(processedFrames=len(frames), progress=round(min(1., (t-params['start'])/params['seconds']), 4),
                           imageSize=[frame.width, frame.height])
                if len(frames) % 5 == 0:
                    write_json(path/(job['id']+'.meta.json'), job)
        if signature(folder) != job['sourceSignature']:
            raise ValueError('分析期间原始录制发生变化')
        if not frames and not stop.is_set():
            raise ValueError('所选时间段未解码出可分析帧')
        job.update(status='cancelled' if stop.is_set() else 'complete', progress=1 if not stop.is_set() else job['progress'],
                   elapsedSeconds=round(time.monotonic()-begun, 2),
                   objectCount=sum(len(f['objects']) for f in frames),
                   framesWithLaneCandidates=sum(bool(f['lanes']) for f in frames))
        if inference_ms:
            import numpy as np
            job['timing']={'sampleCount':len(inference_ms),'sampleMeanMs':float(np.mean(inference_ms)),
                           'sampleP50Ms':float(np.percentile(inference_ms,50)),'sampleP95Ms':float(np.percentile(inference_ms,95)),
                           'scope':'RGB conversion + inference + evidence; elapsedSeconds includes initialization and decode, excludes final JSON write'}
        write_json(path/(job['id']+'.json'), dict(job, frames=frames))
    except Exception as error:
        job.update(status='failed', error=str(error), elapsedSeconds=round(time.monotonic()-begun, 2))
    finally:
        try:
            write_json(path/(job['id']+'.meta.json'), job)
        finally:
            with LOCK:
                ACTIVE.pop(job['id'], None)
