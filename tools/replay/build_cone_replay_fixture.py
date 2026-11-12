"""Build a replay fixture from real road footage plus real cone-model output.

The fixture is intentionally NOT a phone recording: the clip is re-encoded from a
real session, the cone log is produced by running the experimental model on the
decoded frames of that clip, and the sensor/receive/complete timestamps are made
up so the replay UI can exercise its source-frame path. Every generated file
keeps the provenance in manifest.json and session.json. Boxes are real model
output on real pixels; timing and cadence are not phone evidence.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from experiment_cones import ConeDetector  # noqa: E402

FPS = 15


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def transcode(source, start, end, destination):
    """Copy the requested real time range into a small H.264 clip.

    Source timestamps are kept (shifted to start at zero) so the clip plays at the
    real cadence; the CSV below is written from the encoded timestamps, not an
    assumed frame rate.
    """
    container = av.open(str(source))
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    container.seek(int(start / time_base), stream=stream, backward=True)
    width, height = stream.codec_context.width, stream.codec_context.height
    output = av.open(str(destination), 'w')
    encoder = output.add_stream('libx264', rate=FPS)
    encoder.width, encoder.height = width, height
    encoder.pix_fmt = 'yuv420p'
    encoder.options = {'crf': '26', 'preset': 'veryfast'}
    base = None
    written = 0
    for frame in container.decode(stream):
        timestamp = float(frame.pts * time_base)
        if timestamp < start:
            continue
        if timestamp > end:
            break
        if base is None:
            base = frame.pts
        frame.pts -= base
        for packet in encoder.encode(frame):
            output.mux(packet)
        written += 1
    for packet in encoder.encode():
        output.mux(packet)
    output.close()
    container.close()
    return width, height, written


def frame_times(path):
    """Timestamps of every decoded frame of the generated clip, in seconds."""
    container = av.open(str(path))
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    times = [float(frame.pts * time_base) for frame in container.decode(stream)]
    container.close()
    return times


def sample_frames(path, targets):
    """Return the first decoded frame at or after each target, in target order."""
    container = av.open(str(path))
    stream = container.streams.video[0]
    time_base = float(stream.time_base)
    found = []
    index = 0
    for frame in container.decode(stream):
        timestamp = float(frame.pts * time_base)
        while index < len(targets) and timestamp >= targets[index] - 1e-6:
            found.append((timestamp, frame.to_ndarray(format='rgb24')))
            index += 1
        if index == len(targets):
            break
    container.close()
    if len(found) != len(targets):
        raise ValueError(f'only {len(found)} of {len(targets)} sample frames decoded')
    return found


def build(source, start, end, destination, step, threshold):
    source_video = source / 'camera.mp4'
    meta = json.loads((source / 'session.json').read_text(encoding='utf-8-sig'))
    destination.mkdir(parents=True, exist_ok=True)
    clip = destination / 'camera.mp4'
    width, height, frame_count = transcode(source_video, start, end, clip)
    times = frame_times(clip)
    if frame_count < FPS or len(times) != frame_count:
        raise ValueError('clip too short or frame count mismatch')

    origin = int(meta['startedElapsedNs']) + int(round(start * 1e9))
    rows = ['frame_index,codec_pts_us,sensor_timestamp_ns,elapsed_receive_ns']
    for index, timestamp in enumerate(times):
        sensor = origin + int(round(timestamp * 1e9))
        rows.append(f'{index},{int(round(timestamp * 1e6))},{sensor},{sensor + 90000000}')
    (destination / 'camera_timestamps.csv').write_text('\n'.join(rows) + '\n', encoding='utf-8')

    duration = times[-1]
    targets = []
    at = 1.0
    while at <= duration - 1.0:
        targets.append(round(at, 3))
        at += step
    if not targets:
        raise ValueError('no samples fit in the clip')
    frames = sample_frames(clip, targets)

    model_path = Path(__file__).resolve().parent / 'models/coneslayer-experiment/coneslayer-simplified.onnx'
    engine = ConeDetector(model_path)
    records = []
    previous_received = None
    for target, (decoded_at, rgb) in zip(targets, frames):
        begin = time.perf_counter()
        objects = engine.infer(rgb, threshold)
        inference_ms = (time.perf_counter() - begin) * 1000
        sensor = origin + int(round(target * 1e9))
        received = sensor + 150_000_000
        if previous_received is not None and received - previous_received < 3_000_000_000:
            raise ValueError('cadence below the three second contract')
        completed = received + int(round(inference_ms * 1e6))
        previous_received = received
        boxes = [[round(v, 6) for v in o['box']] + [round(o['score'], 6)] for o in objects]
        records.append({
            'schemaVersion': 1,
            'sensorTimestampNs': sensor,
            'receivedNs': received,
            'completedNs': completed,
            'experimental': True,
            'scope': 'orange cone candidates only; no clearance inference',
            'coordinateSpace': 'normalized_camera_yuv_unrotated',
            'imageWidth': width,
            'imageHeight': height,
            'boxes': boxes,
            'inferenceAndPreparationMs': round(inference_ms, 3),
            'totalFromReceivedMs': round((completed - received) / 1e6, 3),
        })
        print(f'{target:6.2f}s decoded={decoded_at:6.3f}s boxes={len(boxes)}', flush=True)
    (destination / 'cone-candidates.jsonl').write_text(
        ''.join(json.dumps(r, separators=(',', ':')) + '\n' for r in records), encoding='utf-8')

    config = {
        'analysisIntervalMs': 1000,
        'renderPreview': False,
        'coneExperiment': True,
        'coneIntervalMs': 3000,
        'coneTimingPolicy': 'sequential after vehicle log; separate completion timestamp',
        'fixture': True,
    }
    (destination / 'perception-config.json').write_text(json.dumps(config, indent=2), encoding='utf-8')

    wall = int(meta['startedWallMs']) + int(round((origin - int(meta['startedElapsedNs'])) / 1e6))
    session = {
        'id': destination.name,
        'startedElapsedNs': origin,
        'startedWallMs': wall,
        'status': 'STOPPED',
        'testFixture': True,
        'sourceSession': source.name,
        'note': (f'Derived cone replay fixture from {source.name} {start:.3f}-{end:.3f}s; '
                 'real decoded frames and real model boxes, synthesized replay timestamps'),
        'events': [
            {'elapsedNs': origin, 'wallMs': wall, 'type': 'session_created', 'message': 'fixture'},
            {'elapsedNs': origin + 100000000, 'wallMs': wall + 100,
             'type': 'session_stopped', 'message': 'fixture'},
        ],
    }
    (destination / 'session.json').write_text(json.dumps(session, indent=2), encoding='utf-8')

    manifest = {
        'fixture': True,
        'note': ('Not a phone recording. Clip re-encoded from real footage; cone boxes are '
                 'real model output on the decoded clip frames; cadence/timestamps synthesized.'),
        'sourceSession': source.name,
        'sourceVideoSha256': sha256(source_video),
        'sourceRangeSeconds': [start, end],
        'clipSeconds': round(duration, 3),
        'clipFrames': frame_count,
        'clipSha256': sha256(clip),
        'imageSize': [width, height],
        'model': str(model_path.relative_to(Path(__file__).resolve().parent)),
        'modelSha256': sha256(model_path),
        'threshold': threshold,
        'sampleStepSeconds': step,
        'samples': [{'sourceSeconds': round((r['sensorTimestampNs'] - origin) / 1e9, 3),
                     'boxes': len(r['boxes'])} for r in records],
        'limits': ['orange cones only', 'no clearance or accuracy claim', 'not phone timing',
                   'single scene, not an independent validation set'],
    }
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--session', type=Path, required=True)
    parser.add_argument('--start', type=float, required=True)
    parser.add_argument('--end', type=float, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--step', type=float, default=3.2)
    parser.add_argument('--threshold', type=float, default=0.54)
    args = parser.parse_args()
    if not 0 <= args.start < args.end <= 8192:
        raise ValueError('bad range')
    manifest = build(args.session, args.start, args.end, args.out, args.step, args.threshold)
    print(json.dumps({k: manifest[k] for k in ('clipSeconds', 'clipFrames', 'samples', 'threshold')}, indent=1))


if __name__ == '__main__':
    main()

