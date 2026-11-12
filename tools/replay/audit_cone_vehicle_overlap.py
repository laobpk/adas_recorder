"""Evaluate same-frame vehicle overlap on previously frozen positive cone probes."""
import argparse,json,hashlib
from pathlib import Path
import av
from experiment_yolop_objects import Detector
from cone_vehicle_evidence import assess

def main():
    a=argparse.ArgumentParser();a.add_argument('session',type=Path);a.add_argument('probes',type=Path);a.add_argument('--output',type=Path,required=True);args=a.parse_args()
    probes=json.loads(args.probes.read_text(encoding='utf-8'));engine=Detector();c=av.open(str(args.session/'camera.mp4'));s=c.streams.video[0];rows=[]
    for p in probes['frames']:
        if not p['objects']:continue
        c.seek(int(p['requested']/float(s.time_base)),stream=s,backward=True)
        for f in c.decode(s):
            if float(f.pts*s.time_base)>=p['requested']:break
        rgb=f.to_ndarray(format='rgb24')
        if hashlib.sha256(rgb.tobytes()).hexdigest()!=p['rgbSha256']:raise ValueError('Different source frame')
        vehicles=engine.infer(rgb,.35)
        rows.append(dict(time=p['time'],vehicles=vehicles,cones=[dict(o,vehicleEvidence=assess(o['box'],vehicles)) for o in p['objects']]))
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(dict(vehicleModelSha256=engine.sha,coneModelSha256=probes['modelSha256'],vehicleThreshold=.35,frames=rows),ensure_ascii=False,indent=2),encoding='utf-8');print('frames',len(rows))
if __name__=='__main__':main()
