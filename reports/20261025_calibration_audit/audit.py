"""Development audit: image-motion gate and training-only block sensitivity."""
import csv
import hashlib
import json
from pathlib import Path
import av
import cv2
import numpy as np

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
REPORTS=OUT.parent
cv2.setNumThreads(2)
src=REPORTS/'20261025_calibration_175657/validation.json'
validation=json.loads(src.read_text())
corners=np.load(src.parent/'validation_points.npz')['points']
targets=[r for r in validation['frames'] if r.get('distinct')]
assert len(targets)==len(corners)
lookup={round(r['time'],5):(r,p) for r,p in zip(targets,corners)}
with (ROOT/'20261025_175657/camera_timestamps.csv').open() as f:
    exposures={int(r['codec_pts_us']):int(r['exposure_time_ns'])/1e9 for r in csv.DictReader(f)}
rows=[]
previous=None
with av.open(str(ROOT/'20261025_175657/camera.mp4')) as c:
    for frame in c.decode(video=0):
        t=float(frame.time)
        gray=frame.to_ndarray(format='gray')
        entry=lookup.get(round(t,5))
        if entry:
            r,p=entry
            row={'time':t,'rmsPx':r['rmsPx'],'accepted':False}
            if previous:
                old_t,old_gray=previous
                back,s1,_=cv2.calcOpticalFlowPyrLK(gray,old_gray,p,None)
                forward,s2,_=cv2.calcOpticalFlowPyrLK(old_gray,gray,back,None)
                fb=np.linalg.norm(forward-p,axis=2).ravel()
                good=(s1.ravel()==1)&(s2.ravel()==1)&(fb<=1)
                # MP4 time-base quantization may differ from codec CSV by microseconds.
                nearest=min(exposures,key=lambda x:abs(x-t*1e6))
                delta=abs(nearest-t*1e6)
                exposure=exposures[nearest] if delta<=20 else None
                row['exposureMatchDeltaUs']=delta
                row['trackedFraction']=float(good.mean())
                row['exposureSeconds']=exposure
                if good.sum()>=49 and exposure is not None:
                    speed=np.linalg.norm(back-p,axis=2).ravel()[good]/(t-old_t)
                    blur=float(np.percentile(speed,90)*exposure)
                    row['estimatedMotionBlurPx']=blur
                    row['accepted']=blur<=.5
                    row['reason']='low_motion' if row['accepted'] else 'motion_above_gate'
                else: row['reason']='insufficient_flow_or_exposure'
            rows.append(row)
        previous=(t,gray)

def stats(items):
    e=[r['rmsPx'] for r in items]
    return {'count':len(e),'median':float(np.median(e)) if e else None,'max':max(e) if e else None,'over1_5':sum(x>1.5 for x in e)}

train=np.load(REPORTS/'20261025_calibration_173245/classic_points.npz')['points']
base=json.loads((REPORTS/'20261025_calibration_173245/classic_diagnostic_fit.json').read_text())
board=np.zeros((54,3),np.float32)
board[:,:2]=np.mgrid[0:9,0:6].T.reshape(-1,2)*.0249
fits=[]
# Keep original holdout untouched: sensitivity uses only original training indices.
indices=np.array(base['trainingIndices'])
for block in np.array_split(indices,5):
    keep=[int(i) for i in indices if i not in block]
    rms,K,D,_,_=cv2.calibrateCamera([board]*len(keep),[train[i] for i in keep],(1280,720),None,None)
    fits.append({'omittedTrainingIndices':block.tolist(),'rms':rms,'cameraMatrix':K.tolist(),'distortion':D.ravel().tolist()})
result={'sourceValidationSha256':hashlib.sha256(src.read_bytes()).hexdigest(),
 'scope':'post-hoc development audit; no untouched acceptance set; no parameter deployment',
 'gate':{'minimumTracked':49,'maximumForwardBackwardPx':1,'maximumEstimatedMotionBlurPx':.5},
 'all':stats(rows),'lowMotion':stats([r for r in rows if r['accepted']]),'frames':rows,
 'trainingBlockSensitivity':fits,'originalIntrinsicsUnchanged':True}
(OUT/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({'all':result['all'],'lowMotion':result['lowMotion'],
 'fxRange':[min(f['cameraMatrix'][0][0] for f in fits),max(f['cameraMatrix'][0][0] for f in fits)],
 'fyRange':[min(f['cameraMatrix'][1][1] for f in fits),max(f['cameraMatrix'][1][1] for f in fits)],
 'flagged':[r for r in rows if not r['accepted']]}))
