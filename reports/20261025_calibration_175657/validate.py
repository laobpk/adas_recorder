"""Independent session evaluation with frozen 173245 intrinsics; no refitting."""
import hashlib
import json
from pathlib import Path
import av
import cv2
import numpy as np

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
SOURCE=OUT.parent/'20261025_calibration_173245/classic_diagnostic_fit.json'
fit=json.loads(SOURCE.read_text(encoding='utf-8'))
K=np.array(fit['cameraMatrix'],dtype=np.float64)
D=np.array(fit['distortionCoefficients'],dtype=np.float64)
board=np.zeros((54,3),np.float32)
board[:,:2]=np.mgrid[0:9,0:6].T.reshape(-1,2)*.0249
cv2.setNumThreads(2)
rows,points,thumbs=[],[],[]
target=0
decoded=0
with av.open(str(ROOT/'20261025_175657/camera.mp4')) as c:
    for f in c.decode(video=0):
        decoded+=1
        t=float(f.time)
        if t<target: continue
        target+=2
        im=f.to_ndarray(format='bgr24')
        assert im.shape[:2]==(720,1280)
        gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
        ok,corners=cv2.findChessboardCorners(gray,(9,6),cv2.CALIB_CB_ADAPTIVE_THRESH|cv2.CALIB_CB_NORMALIZE_IMAGE)
        row={'time':t,'found':bool(ok)}
        if ok:
            corners=cv2.cornerSubPix(gray,corners,(5,5),(-1,-1),(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_MAX_ITER,30,.01))
            unique=not any(min(float(np.sqrt(np.mean((corners-p)**2))),float(np.sqrt(np.mean((corners[::-1]-p)**2))))<3 for p in points)
            row['distinct']=unique
            if unique: points.append(corners.copy())
            success,rvec,tvec=cv2.solvePnP(board,corners,K,D)
            row['poseSolved']=bool(success)
            if success:
                proj,_=cv2.projectPoints(board,rvec,tvec,K,D)
                row['rmsPx']=float(np.sqrt(np.mean(np.sum((proj-corners)**2,axis=2))))
            cv2.drawChessboardCorners(im,(9,6),corners,True)
        cv2.imwrite(str(OUT/f'frame_{t:06.2f}.jpg'),im)
        small=cv2.resize(im,(384,216))
        cv2.putText(small,f'{t:.2f}s '+(f"err={row['rmsPx']:.2f}" if 'rmsPx' in row else 'no board'),(8,20),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,255),1)
        thumbs.append(small)
        rows.append(row)
for start in range(0,len(thumbs),12):
    batch=thumbs[start:start+12]
    while len(batch)%3: batch.append(np.zeros_like(batch[0]))
    cv2.imwrite(str(OUT/f'contact_{start//12+1}.jpg'),np.vstack([np.hstack(batch[i:i+3]) for i in range(0,len(batch),3)]))
errors=[r['rmsPx'] for r in rows if r.get('distinct') and 'rmsPx' in r]
result={'session':'20261025_175657','sourceFitSha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'intrinsicsRefitted':False,'decodedFrames':decoded,'sampled':len(rows),'found':sum(r['found'] for r in rows),'distinct':len(points),'frames':rows}
if errors:
    result.update(medianErrorPx=float(np.median(errors)),p95ErrorPx=float(np.percentile(errors,95)),maxErrorPx=max(errors),over1_5Px=sum(e>1.5 for e in errors))
if points:
    xy=np.concatenate(points).reshape(-1,2)
    result['coverageFraction']=cv2.contourArea(cv2.convexHull(xy))/(1280*720)
    result['centroidGridCells']=len({(min(2,int(p[:,0,0].mean()/1280*3)),min(2,int(p[:,0,1].mean()/720*3))) for p in points})
np.savez(OUT/'validation_points.npz',points=np.array(points))
(OUT/'validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='frames'}))
