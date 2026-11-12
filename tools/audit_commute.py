"""Read-only telemetry and complete video-decode audit, with sampled contact sheets."""
import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw


def sample_window(folder, start, end, step, tag):
    folder=Path(folder);output=folder/'quality_20261016';output.mkdir(exist_ok=True)
    tiles=[]
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for target in np.arange(start,end+.01,step):
            container.seek(int(target/stream.time_base),stream=stream,backward=True)
            for frame in container.decode(video=0):
                t=float(frame.pts*frame.time_base)
                if t>=target:
                    picture=frame.to_image();picture.save(output/f'{tag}_{t:.3f}s.jpg',quality=92)
                    picture.thumbnail((320,180));tiles.append((t,picture));break
    for page in range((len(tiles)+11)//12):
        group=tiles[page*12:(page+1)*12];sheet=Image.new('RGB',(1280,202*((len(group)+3)//4)),(245,245,245));draw=ImageDraw.Draw(sheet)
        for i,(t,picture) in enumerate(group):
            x=(i%4)*320;y=(i//4)*202;sheet.paste(picture,(x,y));draw.text((x+4,y+182),f'{int(t//60):02d}:{t%60:04.1f} | {t:.3f}s',fill=(0,0,0))
        sheet.save(output/f'{tag}_contact_{page+1}.jpg',quality=92)


def audit(folder):
    meta = json.loads((folder / 'session.json').read_text(encoding='utf-8'))
    def read(name):
        with (folder / name).open(encoding='utf-8', newline='') as stream:
            return list(csv.DictReader(stream))
    start = meta['startedElapsedNs']
    wall = lambda ns: datetime.fromtimestamp((meta['startedWallMs']+(int(ns)-start)/1e6)/1000,
                                             timezone(timedelta(hours=8))).isoformat(timespec='milliseconds')
    camera, gps, imu, health = [read(name+'.csv') for name in ('camera_timestamps','gps','imu','health')]
    origin = int(camera[0]['sensor_timestamp_ns'])
    def timing(rows, key, threshold):
        ts = np.array([int(r[key]) for r in rows], dtype=np.int64)
        if not len(ts):
            return {'count': 0}
        delta = np.diff(ts)/1e9
        return {'count': len(ts), 'first_s': (int(ts[0])-origin)/1e9, 'last_s': (int(ts[-1])-origin)/1e9,
                'rate_hz': (len(ts)-1)/((int(ts[-1])-int(ts[0]))/1e9) if len(ts)>1 else None,
                'nonincreasing': int(np.sum(delta<=0)),
                'median_ms': float(np.median(delta)*1000) if len(delta) else None,
                'p99_ms': float(np.percentile(delta,99)*1000) if len(delta) else None,
                'max_ms': float(max(delta)*1000) if len(delta) else None,
                'gaps': [{'start_s': (int(ts[i])-origin)/1e9, 'end_s': (int(ts[i+1])-origin)/1e9,
                          'start_wall': wall(ts[i]), 'end_wall': wall(ts[i+1]), 'seconds': float(delta[i])}
                         for i in np.flatnonzero(delta>threshold)]}
    def numeric(rows,key):
        values=np.array([float(r[key]) for r in rows]);values=values[np.isfinite(values)]
        return {'min':float(min(values)),'median':float(np.median(values)),'max':float(max(values)),
                'first':float(values[0]),'last':float(values[-1])} if len(values) else None
    duration=(meta['events'][-1]['elapsedNs']-start)/1e9
    result={'session':folder.name,'profile':meta.get('vehicleProfile'),'status':meta['status'],
            'start_wall':wall(start),'stop_wall':wall(meta['events'][-1]['elapsedNs']),
            'session_seconds':duration,'video_origin_wall':wall(origin),
            'camera':timing(camera,'sensor_timestamp_ns',.2),
            'gps':timing(gps,'location_elapsed_ns',3),
            'imu':{kind:timing([r for r in imu if r['type']==kind],'sensor_timestamp_ns',.1)
                   for kind in ('accel','gyro')},
            'health':timing(health,'elapsed_ns',3),
            'gps_accuracy_m':numeric(gps,'accuracy_m'),'gps_speed_mps':numeric(gps,'speed_mps'),
            'battery_temp_c':numeric(health,'battery_temp_c'),'battery_pct':numeric(health,'battery_pct'),
            'thermal':dict(Counter(r['thermal_status'] for r in health)),
            'health_flags':{key:dict(Counter(r.get(key,'missing') for r in health)) for key in
                ('interactive','wake_lock_held','battery_optimization_exempt','background_restricted','device_idle')},
            'events':meta['events']}
    result['screen_transitions']=[{'wall':wall(r['elapsed_ns']),'video_s':(int(r['elapsed_ns'])-origin)/1e9,
                                   'interactive':r.get('interactive')}
                                  for i,r in enumerate(health) if i==0 or r.get('interactive')!=health[i-1].get('interactive')]
    lag=np.array([(int(r['elapsed_receive_ns'])-int(r['sensor_timestamp_ns']))/1e6 for r in camera])
    result['callback_latency_ms']={'median':float(np.median(lag)),'max':float(max(lag))}
    result['gps_fix_latency_ms']=numeric([{'v':(int(r['elapsed_ns'])-int(r['location_elapsed_ns']))/1e6} for r in gps],'v')
    if gps:
        result['gps_tail_seconds']=(meta['events'][-1]['elapsedNs']-int(gps[-1]['location_elapsed_ns']))/1e9
    output=folder/'quality_20261016';output.mkdir(exist_ok=True)
    samples=[];pts=[];errors=[];frame_count=0;next_sample=30.;dimensions=None;corrupt=0
    try:
        with av.open(str(folder/'camera.mp4')) as container:
            stream=container.streams.video[0]
            result['video_stream']={'codec':stream.codec_context.name,'width':stream.width,'height':stream.height,
                'duration_s':float(stream.duration*stream.time_base) if stream.duration else None,
                'average_rate':float(stream.average_rate) if stream.average_rate else None,
                'metadata':dict(stream.metadata)}
            for frame in container.decode(video=0):
                frame_count+=1;corrupt+=bool(frame.is_corrupt)
                if frame.pts is None:continue
                t=float(frame.pts*frame.time_base);pts.append(t)
                if t>=next_sample:
                    image=frame.to_image();dimensions=image.size
                    image.save(output/f'frame_{t:.3f}s.jpg',quality=90)
                    gray=np.asarray(image.convert('L'))
                    samples.append({'seconds':t,'wall':wall(origin+round(t*1e9)),
                        'mean_gray':float(gray.mean()),'dark_fraction':float((gray<16).mean()),
                        'bright_fraction':float((gray>245).mean()),'file':f'frame_{t:.3f}s.jpg'})
                    next_sample+=180
    except Exception as error:
        errors.append(str(error))
    video_delta=np.diff(pts)
    result['decode']={'frames':frame_count,'corrupt_frames':corrupt,'errors':errors,
        'first_pts':pts[0] if pts else None,'last_pts':pts[-1] if pts else None,
        'pts_nonincreasing':int(np.sum(video_delta<=0)),
        'max_pts_gap_s':float(max(video_delta)) if len(video_delta) else None}
    if len(pts)==len(camera):
        offsets=np.array(pts)-np.array([int(r['codec_pts_us']) for r in camera])/1e6
        result['decode']['csv_pts_offset_ms']={'min':float(min(offsets)*1000),'max':float(max(offsets)*1000)}
    result['samples']=samples
    for page in range((len(samples)+11)//12):
        subset=samples[page*12:(page+1)*12]
        sheet=Image.new('RGB',(1280,202*((len(subset)+3)//4)),(245,245,245));draw=ImageDraw.Draw(sheet)
        for i,sample in enumerate(subset):
            thumb=Image.open(output/sample['file']);thumb.thumbnail((320,180))
            x=(i%4)*320;y=(i//4)*202;sheet.paste(thumb,(x,y))
            draw.text((x+4,y+182),f"{sample['seconds']/60:.2f} min | {sample['wall'][11:19]}",fill=(0,0,0))
        sheet.save(output/f'contact_{page+1}.jpg',quality=92)
    (output/'metrics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('samples','events')},ensure_ascii=True),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('sessions',nargs='+',type=Path)
    for folder in parser.parse_args().sessions:audit(folder)
