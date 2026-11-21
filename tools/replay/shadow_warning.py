"""Causal TTC review on recorded video, with two shadow-only warning levels."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import av

from experiment_yolop_objects import Detector
from refinement import iou

ROOT = Path(__file__).resolve().parents[2]
SESSION = '20261106_073531'
HORIZON = .445
DETECTOR_SCORE = .35
CONTROL_WINDOWS = ((58, 69), (131, 142), (194, 205), (1086, 1097), (2789, 2801))


def speed_decreases(folder):
    """Rank falls over three consecutive GPS fixes. This does not identify brake use."""
    with (folder / 'camera_timestamps.csv').open(encoding='utf-8-sig') as stream:
        origin = int(next(csv.DictReader(stream))['sensor_timestamp_ns'])
    fixes = []
    with (folder / 'gps.csv').open(encoding='utf-8-sig', newline='') as stream:
        for record in csv.DictReader(stream):
            try:
                time = (int(record['location_elapsed_ns']) - origin) / 1e9
                speed = float(record['speed_mps'])
                accuracy = float(record['accuracy_m'])
            except (KeyError, ValueError, TypeError):
                fixes.append(None)
                continue
            valid = time >= 0 and math.isfinite(speed) and speed >= 0 and 0 < accuracy <= 15
            fixes.append((time, speed) if valid else None)
    candidates = []
    for a, b, c in zip(fixes, fixes[1:], fixes[2:]):
        if not all((a, b, c)):
            continue
        if not (.4 <= b[0]-a[0] <= 1.5 and .4 <= c[0]-b[0] <= 1.5
                and a[1] >= 5 and a[1] > b[1] > c[1] and c[0]-a[0] >= 1.5):
            continue
        acceleration = (c[1]-a[1])/(c[0]-a[0])
        if acceleration <= -1.5:
            candidates.append(dict(start=a[0], end=c[0], fromMps=a[1], toMps=c[1], meanMps2=acceleration))
    separate = []
    for item in sorted(candidates, key=lambda x: x['meanMps2']):
        if all(abs(item['start']-old['start']) >= 16 for old in separate):
            separate.append(item)
    return separate


def ttc_estimate(history):
    if len(history) < 4 or history[-1][0]-history[0][0] < .28:
        return None
    slopes = [(math.log(b[1])-math.log(a[1]))/(b[0]-a[0])
              for i, a in enumerate(history) for b in history[i+1:]]
    rate = median(slopes)
    # Include both signs so box jitter while following cannot be treated as steady approach.
    if rate <= .02 or history[-1][1] <= history[0][1]:
        return None
    return 1/rate


def lead_observation(boxes, time, history, previous, track, lines, gap):
    candidates = []
    beyond_band = False
    for obj in boxes:
        x1,y1,x2,y2 = obj['box']
        x = (x1+x2)/2
        if not .465 < y2 <= .86 or y2-y1 < .03:
            continue
        left = lines['left']['slope']*y2 + lines['left']['intercept']
        right = lines['right']['slope']*y2 + lines['right']['intercept']
        if left <= x <= right:
            # Exclude centers immediately on the path boundary from the selected lead.
            if min(x-left,right-x) < .015:
                beyond_band = True
            else:
                candidates.append(obj['box'])
    if not candidates:
        return dict(time=time, track=None, box=None, ttc=None,
                    reason='path_boundary_uncertain' if beyond_band else 'no_path_lead'), [], None, track
    box = max(candidates,key=lambda b:b[3])
    same = previous is not None and 0 < time-history[-1][0] <= gap and iou(box,previous) >= .35
    if not same:
        track += 1
        history = []
    x = (box[0]+box[2])/2
    history = [item for item in history if time-item[0] <= 1.25] + [(time,box[3]-HORIZON,x)]
    ttc = ttc_estimate(history)
    reason = 'warming_up' if len(history) < 4 else 'approach_unverified'
    if len(history) >= 4 and abs(x-history[0][2])/(time-history[0][0]) > .04:
        reason,ttc = 'lateral_motion',None
    if ttc is not None:
        reason = 'image_ttc'
    return dict(time=time,track=track,box=box,ttc=ttc,reason=reason), history, box, track


def event_levels(rows, hz, fcw, aeb):
    """Assign levels when two adjacent distinct observations support a threshold."""
    events = []
    max_gap = 1.75/hz
    for level,threshold in (('following',fcw),('aeb_shadow',aeb)):
        run = []
        for row in [*rows,None]:
            qualifies = (row is not None and row['track'] is not None and row['ttc'] is not None
                         and 0 < row['ttc'] < threshold)
            adjacent = (qualifies and run and run[-1]['track']==row['track']
                        and 0 < row['time']-run[-1]['time'] <= max_gap)
            if run and not adjacent:
                if len(run)>=2:
                    events.append(dict(level=level, firstShortS=run[0]['time'], triggerS=run[1]['time'],
                                       endS=run[-1]['time'], samples=len(run),
                                       minTtcS=min(r['ttc'] for r in run), track=run[0]['track']))
                run=[]
            if qualifies:
                run.append(row)
    return sorted(events,key=lambda event:(event['triggerS'],event['level']))


def matched_speed_drop(event, window):
    evidence = window.get('speedDrop')
    if not evidence:
        return None
    trigger = event['triggerS']
    if trigger < evidence['start']-4 or trigger > evidence['end']+4:
        return None
    relation = ('drop_after_trigger' if trigger < evidence['start'] else
                'drop_before_trigger' if trigger > evidence['end'] else 'trigger_in_drop_interval')
    return dict(relation=relation, triggerMinusDropStartS=round(trigger-evidence['start'],3))


def analyze_video(detector, folder, window, lines, hz):
    rows = []
    start,end=window['start'],window['end']
    target=start
    previous=None
    history=[]
    track=0
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        container.seek(int(start/float(stream.time_base)),stream=stream,backward=True)
        for frame in container.decode(stream):
            time=float(frame.pts*stream.time_base)
            if time >= end:
                break
            if time < target-.000001:
                continue
            objects=detector.infer(frame.to_ndarray(format='rgb24'),DETECTOR_SCORE)
            row,history,previous,track=lead_observation(objects,time,history,previous,track,lines,1.75/hz)
            rows.append(row)
            target=start+(math.floor((time-start)*hz+.000001)+1)/hz
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data_root',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--hz',type=int,choices=(5,10),default=5)
    parser.add_argument('--fcw',type=float,default=3.0)
    parser.add_argument('--aeb',type=float,default=1.5)
    parser.add_argument('--max-speed-drop-windows',type=int,default=6,choices=range(1,11))
    args=parser.parse_args()
    if not 0 < args.aeb < args.fcw < 15:
        parser.error('Require 0 < aeb < fcw < 15')
    folder=args.data_root/SESSION
    calibration=(ROOT/'calibration/sessions'/f'{SESSION}.json').read_bytes()
    lines=json.loads(calibration)
    if lines.get('session')!=SESSION:
        raise ValueError('Expected same-session image-space reference')
    args.output.mkdir(parents=True,exist_ok=True)
    detector=Detector()
    drops=speed_decreases(folder)
    windows=[dict(kind='speed_drop',start=item['start']-7,end=item['end']+3,speedDrop=item)
             for item in drops[:args.max_speed_drop_windows]]
    windows.extend(dict(kind='prior_false_alarm_window',start=start,end=end) for start,end in CONTROL_WINDOWS)
    for window in windows:
        rows=analyze_video(detector,folder,window,lines,args.hz)
        events=event_levels(rows,args.hz,args.fcw,args.aeb)
        for event in events:
            event['speedDropEvidence']=matched_speed_drop(event,window)
        window.update(rows=rows,events=events)
        print(window['kind'],round(window['start'],2),len(rows),len(events),flush=True)
    report=dict(scope='Image-space shadow analysis. GPS speed decreases are contextual evidence only.',
                session=SESSION,hz=args.hz,followingThresholdS=args.fcw,aebThresholdS=args.aeb,
                modelSha256=detector.sha,calibrationSha256=hashlib.sha256(calibration).hexdigest(),
                gpsSha256=hashlib.sha256((folder/'gps.csv').read_bytes()).hexdigest(),
                gpsRankedSpeedDrops=len(drops),windows=windows)
    (args.output/'results.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')


if __name__=='__main__':
    main()
