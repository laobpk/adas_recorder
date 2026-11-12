"""Read-only phone inference log summary; no invented boxes or detection accuracy."""
import json
import math
import statistics


def summarize(folder, origin, duration):
    path = folder / 'perception.jsonl'
    result = dict(present=path.is_file(), frames=[], errors=0, invalid=0, invalidBoxes=0, gaps=[],
                  thresholdSeconds=2.5, pipelineMedianMs=None, maxCompletionGapSeconds=None,
                  configuredIntervalMs=None, invalidConfiguration=False, observedCompletionHz=None)
    config = folder / 'perception-config.json'
    if config.is_file():
        try:
            value = json.loads(config.read_text(encoding='utf-8-sig'))
            interval = value['analysisIntervalMs']
            if type(interval) is not int or interval not in (500,1000,2000,3000):
                raise ValueError('Unsupported interval')
            if value.get('samplingPolicy') != 'minimum_start_to_start_no_backlog':
                raise ValueError('Unsupported sampling policy')
            result['configuredIntervalMs'] = interval
        except (ValueError, TypeError, KeyError):
            result['invalidConfiguration'] = True
    if not path.is_file():
        return result
    previous = None
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            try:
                row = json.loads(line)
                if isinstance(row, dict) and 'error' in row:
                    result['errors'] += 1
                    continue
                sensor, received, done = [row[k] for k in ('sensorTimestampNs', 'receivedNs', 'completedNs')]
                count = row['vehicleCandidates']
                if any(type(n) is not int or n <= 0 for n in (sensor, received, done)):
                    raise ValueError('invalid time')
                if not sensor <= received <= done or (previous is not None and done <= previous):
                    raise ValueError('nonmonotonic time')
                if type(count) is not int or count < 0:
                    raise ValueError('invalid count')
                elapsed = (done-received)/1e6
                if not math.isfinite(elapsed):
                    raise ValueError('invalid latency')
                frame = dict(source=(sensor-origin)/1e9,
                    received=(received-origin)/1e9, completed=(done-origin)/1e9,
                    pipelineMs=elapsed, vehicles=count)
                if 'vehicleBoxes' in row:
                    try:
                        w,h=row['imageWidth'],row['imageHeight']
                        boxes=row['vehicleBoxes']
                        if row.get('schemaVersion') != 2 or row.get('coordinateSpace') != 'camera_yuv_unrotated':
                            raise ValueError('unknown coordinate system')
                        if type(w) is not int or type(h) is not int or not 0<w<=8192 or not 0<h<=8192:
                            raise ValueError('invalid dimensions')
                        if not isinstance(boxes,list) or len(boxes)!=count or len(boxes)>100:
                            raise ValueError('invalid box count')
                        for box in boxes:
                            if not isinstance(box,list) or len(box)!=5 or any(type(n) not in (int,float) or not math.isfinite(n) for n in box):
                                raise ValueError('invalid box')
                            x1,y1,x2,y2,score=box
                            if not (0<=x1<x2<=w and 0<=y1<y2<=h and 0<=score<=1):
                                raise ValueError('out of bounds')
                        frame.update(boxes=boxes,imageSize=[w,h])
                    except (ValueError,TypeError,KeyError):
                        result['invalidBoxes'] += 1
                result['frames'].append(frame)
                previous = done
            except (ValueError, TypeError, KeyError):
                result['invalid'] += 1
    frames = result['frames']
    if frames:
        result['pipelineMedianMs'] = statistics.median(f['pipelineMs'] for f in frames)
        intervals = [b['completed']-a['completed'] for a,b in zip(frames,frames[1:])]
        result['maxCompletionGapSeconds'] = max(intervals) if intervals else None
        if intervals:
            result['observedCompletionHz'] = len(intervals)/(frames[-1]['completed']-frames[0]['completed'])
        boundaries = [0] + [max(0,f['completed']) for f in frames] + [duration]
        result['gaps'] = [dict(start=a,end=b,seconds=b-a) for a,b in zip(boundaries,boundaries[1:]) if b-a > 2.5]
    elif duration > 2.5:
        result['gaps'] = [dict(start=0,end=duration,seconds=duration)]
    return result
