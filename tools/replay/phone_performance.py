"""Run or re-summarize real-camera Android analysis and recording benchmarks."""

import argparse
import csv
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from recording_quality import stats, timeline


PACKAGE = 'com.example.adasrecorder'
RUNNER = f'{PACKAGE}.test/{PACKAGE}.GpsThreadRegression'
WARMUP_SECONDS = 5
STAGE_METRICS = ('preprocessMs', 'inferenceAndDecodeMs', 'inputTensorMs', 'modelRunMs',
                 'outputDecodeAndReleaseMs')


def sample_stats(times):
    result = timeline(times)
    return dict(samples=result['count'], nonIncreasing=result['nonIncreasing'],
                gapsOver200ms=len(result['gaps']), intervalsSeconds=result['intervalSeconds'])


def decoded_video(path):
    import av
    pts = []
    missing = 0
    with av.open(str(path)) as video:
        for frame in video.decode(video=0):
            if frame.pts is None:
                missing += 1
            else:
                pts.append(float(frame.pts * frame.time_base))
    if len(pts) < 2:
        raise ValueError(f'{path}: fewer than two decoded video timestamps')
    return dict(frames=len(pts) + missing, missingPts=missing, spanSeconds=pts[-1] - pts[0],
                **sample_stats(pts))


def summarize_case(folder):
    config = json.loads((folder / 'benchmark.json').read_text(encoding='utf-8'))
    analysis_config = json.loads((folder / 'perception-config.json').read_text(encoding='utf-8'))
    if (config['mode'] not in ('video', 'analysis') or
            config['inferenceThreads'] != analysis_config['inferenceThreads'] or
            config['intervalMs'] != analysis_config['analysisIntervalMs'] or
            analysis_config['renderPreview'] or analysis_config['coneExperiment']):
        raise ValueError(f'{folder}: analysis config does not match benchmark')
    start = config['startedNs']
    stop = config['stopRequestedNs']
    steady_start = start + WARMUP_SECONDS * 1_000_000_000
    if not start < steady_start < stop <= config['stoppedNs']:
        raise ValueError(f'{folder}: invalid measurement or STOP time')

    rows = [json.loads(line) for line in (folder / 'perception.jsonl').read_text(encoding='utf-8').splitlines()]
    if any('error' in row or row['completedNs'] < row['receivedNs'] for row in rows):
        raise ValueError(f'{folder}: analysis reported an error or invalid timing')
    for before, after in zip(rows, rows[1:]):
        if (after['receivedNs'] - before['receivedNs'] < config['intervalMs'] * 1_000_000 or
                after['completedNs'] <= before['completedNs']):
            raise ValueError(f'{folder}: analysis cadence or completion order invalid')

    steady = [row for row in rows if steady_start <= row['receivedNs'] <= row['completedNs'] < stop]
    if len(steady) < 2:
        raise ValueError(f'{folder}: fewer than two steady-state analyses')
    with (folder / 'camera_timestamps.csv').open(encoding='utf-8', newline='') as file:
        callbacks = [int(row['sensor_timestamp_ns']) / 1e9 for row in csv.DictReader(file)]
    if len(callbacks) < 2:
        raise ValueError(f'{folder}: fewer than two camera callbacks')

    capabilities = dict(line.split('=', 1) for line in
                        (folder / 'camera_capabilities.txt').read_text(encoding='utf-8').splitlines()
                        if line.startswith(('selectedCameraId=', 'requestedFpsRange=', 'timestampSource=')))
    # Camera2 REALTIME uses the same elapsed-realtime clock as receivedNs/completedNs.
    clock_matched = capabilities.get('timestampSource') == '1'
    stamped = [row for row in steady if clock_matched and 0 < row.get('sensorTimestampNs', 0) <= row['receivedNs']]
    video = folder / 'camera.mp4'
    if video.is_file() != (config['mode'] == 'video'):
        raise ValueError(f'{folder}: MP4 presence does not match benchmark mode')
    duration = (stop - steady_start) / 1e9
    conditions = folder / 'host-conditions.json'
    return dict(case=folder.name, mode=config['mode'], threads=config['inferenceThreads'],
                intervalMs=config['intervalMs'], requestedSeconds=config['requestedSeconds'],
                cameraId=capabilities['selectedCameraId'], requestedFps=capabilities['requestedFpsRange'],
                warmupSeconds=WARMUP_SECONDS, steadySeconds=duration, analyses=len(steady),
                analysisHz=len(steady) / duration, pipelineMs=stats([row['pipelineMs'] for row in steady]),
                captureToDispatchMs=stats([(row['receivedNs'] - row['sensorTimestampNs']) / 1e6 for row in stamped]),
                captureToCompletionMs=stats([(row['completedNs'] - row['sensorTimestampNs']) / 1e6 for row in stamped]),
                hostConditions=json.loads(conditions.read_text(encoding='utf-8')) if conditions.is_file() else None,
                cameraStopMs=(config['stoppedNs'] - stop) / 1e6, cameraCallbacks=sample_stats(callbacks),
                video=decoded_video(video) if video.is_file() else None,
                **{name: stats([row[name] for row in steady if name in row]) for name in STAGE_METRICS})


def summarize(directory):
    cases = [summarize_case(folder) for folder in sorted(directory.glob('camera-perf-*'))
             if (folder / 'benchmark.json').is_file()]
    if not cases:
        raise ValueError(f'{directory}: no completed benchmark cases')
    pairs = []
    for video in cases:
        if video['mode'] != 'video':
            continue
        keys = ('threads', 'intervalMs', 'requestedSeconds', 'cameraId', 'requestedFps')
        for analysis in cases:
            if analysis['mode'] != 'analysis' or any(video[key] != analysis[key] for key in keys):
                continue
            pairs.append(dict(threads=video['threads'], intervalMs=video['intervalMs'],
                              recordingCase=video['case'], analysisOnlyCase=analysis['case'],
                              recordingHz=video['analysisHz'], analysisOnlyHz=analysis['analysisHz'],
                              differenceHz=analysis['analysisHz'] - video['analysisHz']))
    return dict(cases=cases, comparisons=pairs)


def battery_temperature(adb):
    reading = adb('shell', 'dumpsys', 'battery')
    match = re.search(r'^\s*temperature:\s*(-?\d+)\s*$', reading.stdout, re.MULTILINE)
    if reading.returncode or not match:
        return None
    return int(match[1]) / 10


def starting_temperature(adb, target_c, timeout_s):
    temperature = battery_temperature(adb)
    if target_c is None:
        return temperature
    deadline = time.monotonic() + timeout_s
    while temperature is not None and temperature > target_c and time.monotonic() < deadline:
        time.sleep(min(5, max(0, deadline - time.monotonic())))
        temperature = battery_temperature(adb)
    if temperature is None:
        raise RuntimeError('Cannot read battery temperature from the device')
    if temperature > target_c:
        raise RuntimeError(f'Battery still at {temperature:.1f} C after {timeout_s} s (target <= {target_c:g} C)')
    return temperature


def run_matrix(args):
    def adb(*command, timeout=20):
        return subprocess.run([args.adb, '-s', args.serial, *command], capture_output=True,
                              text=True, encoding='utf-8', errors='replace', timeout=timeout)

    state = adb('get-state')
    if state.returncode or state.stdout.strip() != 'device':
        raise RuntimeError(f'ADB device unavailable: {args.serial}')

    args.output.mkdir(parents=True, exist_ok=False)
    for index, threads in enumerate(args.threads):
        # Alternate which arm leads each pair to reduce consistent order bias.
        analysis_first = args.analysis_first != bool(index % 2)
        modes = ('analysis', 'video') if analysis_first else ('video', 'analysis')
        if args.mode != 'pair':
            modes = (args.mode,)
        for mode in modes:
            if args.max_start_battery_c is not None:
                print(f'Waiting for battery <= {args.max_start_battery_c:g} C before {mode}', flush=True)
            before = starting_temperature(adb, args.max_start_battery_c, args.cooldown_timeout_seconds)
            status = adb('shell', 'run-as', PACKAGE, 'cat', 'shared_prefs/recording_status.xml')
            if status.returncode:
                if 'No such file' not in status.stderr + status.stdout:
                    raise RuntimeError('Cannot verify recorder state: ' + (status.stderr or status.stdout).strip())
            else:
                state = ET.fromstring(status.stdout).findtext("./string[@name='state']", default='IDLE')
                if state in ('RECORDING', 'STARTING', 'STOPPING'):
                    raise RuntimeError(f'Recorder is {state}; finish the current session first')

            thermal_note = f' at {before:.1f} C battery' if before is not None else ''
            print(f'Running {mode} with {threads} inference threads{thermal_note}', flush=True)
            result = adb('shell', 'am', 'instrument', '-w', '-r',
                         '-e', 'performanceMode', mode, '-e', 'inferenceThreads', str(threads),
                         '-e', 'cadenceMs', str(args.interval_ms), '-e', 'testSeconds', str(args.seconds),
                         RUNNER, timeout=args.seconds + 120)
            after = battery_temperature(adb)
            log = args.output / f'{mode}-{threads}.log'
            log.write_text(result.stdout + result.stderr, encoding='utf-8')
            match = re.search(r'^INSTRUMENTATION_RESULT: caseDir=(/[^\r\n]+)$', result.stdout, re.MULTILINE)
            if (result.returncode or not re.search(r'^INSTRUMENTATION_CODE: -1\s*$', result.stdout,
                                                   re.MULTILINE) or not match):
                raise RuntimeError(f'Android benchmark failed; see {log}')
            remote = match[1]
            folder = args.output / remote.rsplit('/', 1)[-1]
            if not re.fullmatch(rf'camera-perf-{mode}-{threads}-[0-9]+', folder.name):
                raise RuntimeError(f'Unexpected benchmark directory; see {log}')
            pull = adb('pull', remote, str(folder), timeout=180)
            if pull.returncode:
                raise RuntimeError('Benchmark download failed: ' + (pull.stderr or pull.stdout).strip())
            conditions = dict(batteryBeforeC=before, batteryAfterC=after,
                              maxStartBatteryC=args.max_start_battery_c)
            (folder / 'host-conditions.json').write_text(json.dumps(conditions, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--summarize', action='store_true', help='Reuse previously downloaded folders')
    parser.add_argument('--serial', help='ADB device serial for live benchmark')
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--threads', nargs='+', type=int, choices=(2, 3, 4), default=[2, 3, 4])
    parser.add_argument('--seconds', type=int, default=30)
    parser.add_argument('--mode', choices=('pair', 'video', 'analysis'), default='pair')
    parser.add_argument('--interval-ms', type=int, default=100)
    parser.add_argument('--analysis-first', action='store_true', help='Reverse the order of each test pair')
    parser.add_argument('--max-start-battery-c', type=float, help='Wait for this battery temperature before each case')
    parser.add_argument('--cooldown-timeout-seconds', type=int, default=240)
    args = parser.parse_args()
    if not args.summarize and (not args.serial or not 10 <= args.seconds <= 60
                               or not 100 <= args.interval_ms <= 3000
                               or len(set(args.threads)) != len(args.threads)):
        parser.error('Live runs require --serial, unique thread counts, 10–60 seconds and 100–3000 ms')
    if args.cooldown_timeout_seconds < 0 or (args.max_start_battery_c is not None
                                            and not 0 < args.max_start_battery_c < 100):
        parser.error('Use a nonnegative cooldown timeout and a battery temperature between 0 and 100 C')
    try:
        if not args.summarize:
            run_matrix(args)
        summary = json.dumps(summarize(args.output), ensure_ascii=False, indent=2, allow_nan=False)
        (args.output / 'summary.json').write_text(summary + '\n', encoding='utf-8')
        print(summary)
    except (OSError, ET.ParseError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
