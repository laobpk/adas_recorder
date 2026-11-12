"""Fixed-board development experiment; selection never uses fit residuals."""
import csv, hashlib, json, sys
from pathlib import Path
import av, cv2, numpy as np

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
sys.path.insert(0,str(ROOT/'adas-recorder/tools/replay'))
import materials
cv2.setNumThreads(2)
session=ROOT/'20261025_175657'
with (session/'camera_timestamps.csv').open() as f:
    exposures={int(r['codec_pts_us']):int(r['exposure_time_ns'])/1e9 for r in csv.DictReader(f)}
rows=[]; candidates={}; target=0.; previous=None
with av.open(str(session/'camera.mp4')) as c:
    for frame in c.decode(video=0):
        t=float(frame.time); gray=frame.to_ndarray(format='gray')
        if t>=target:
            target+=.5
            row={'time':t,'accepted':False,'reason':'board_missing'}
            found,p=cv2.findChessboardCorners(gray,(9,6),cv2.CALIB_CB_ADAPTIVE_THRESH|cv2.CALIB_CB_NORMALIZE_IMAGE)
            if found and previous is not None:
                p=cv2.cornerSubPix(gray,p,(5,5),(-1,-1),(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_MAX_ITER,30,.01))
                old_t,old_gray=previous
                back,s1,_=cv2.calcOpticalFlowPyrLK(gray,old_gray,p,None)
                forward,s2,_=cv2.calcOpticalFlowPyrLK(old_gray,gray,back,None)
                good=(s1.ravel()==1)&(s2.ravel()==1)&(np.linalg.norm(forward-p,axis=2).ravel()<=1)
                nearest=min(exposures,key=lambda x:abs(x-t*1e6))
                row.update(tracked=int(good.sum()),exposureDeltaUs=abs(nearest-t*1e6),reason='flow_or_timestamp')
                if good.sum()>=49 and row['exposureDeltaUs']<=20:
                    blur=float(np.percentile(np.linalg.norm(back-p,axis=2).ravel()[good]/(t-old_t),90)*exposures[nearest])
                    row.update(blurPx=blur,reason='motion')
                    if blur<=.5:
                        row.update(accepted=True,reason='low_motion')
                        # One best-motion sample per fixed 2-second bin, before fitting.
                        slot=int(t//2)
                        if slot not in candidates or blur<candidates[slot][0]['blurPx']:
                            candidates[slot]=(row,p.copy(),frame.to_ndarray(format='bgr24'))
            rows.append(row)
        previous=(t,gray)
selected=[]; points=[]; thumbs=[]
for row,p,im in candidates.values():
    if any(min(float(np.sqrt(np.mean((p-q)**2))),float(np.sqrt(np.mean((p[::-1]-q)**2))))<3 for q in points):
        continue
    points.append(p); selected.append(row)
    cv2.drawChessboardCorners(im,(9,6),p,True)
    small=cv2.resize(im,(384,216))
    cv2.putText(small,f"{row['time']:.2f}s blur={row['blurPx']:.2f}",(5,20),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,255),1)
    thumbs.append(small)
for start in range(0,len(thumbs),12):
    batch=thumbs[start:start+12]
    while len(batch)%3: batch.append(np.zeros_like(batch[0]))
    cv2.imwrite(str(OUT/f'selected_{start//12+1}.jpg'),np.vstack([np.hstack(batch[i:i+3]) for i in range(0,len(batch),3)]))
result={'session':session.name,'role':'development_only','videoSha256':hashlib.sha256((session/'camera.mp4').read_bytes()).hexdigest(),
 'gate':{'everySeconds':.5,'binSeconds':2,'maxBlurPx':.5,'minTracked':49,'maxForwardBackwardPx':1,'maxTimestampDeltaUs':20},
 'sampled':len(rows),'lowMotion':sum(r['accepted'] for r in rows),'selected':selected,'frames':rows,'published':False}
np.savez(OUT/'selected_points.npz',points=np.array(points))
if len(points)>=12:
    fit=materials.solve_points(points,(1280,720),9,6,24.9)
    result['fit']=fit
    board=np.zeros((54,3),np.float32); board[:,:2]=np.mgrid[0:9,0:6].T.reshape(-1,2)*.0249
    indices=np.array(fit['trainingIndices']); fits=[]
    for block in np.array_split(indices,5):
        keep=[int(i) for i in indices if i not in block]
        rms,K,D,_,_=cv2.calibrateCamera([board]*len(keep),[points[i] for i in keep],(1280,720),None,None)
        fits.append({'omitted':block.tolist(),'rms':rms,'K':K.tolist(),'D':D.ravel().tolist()})
    result['sensitivity']=fits
    result['focalSpanPercent']=[100*(max(f['K'][j][j] for f in fits)-min(f['K'][j][j] for f in fits))/fit['cameraMatrix'][j][j] for j in [0,1]]
(OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'sampled':len(rows),'lowMotion':result['lowMotion'],'selected':len(points),'fit':result.get('fit'),'focalSpanPercent':result.get('focalSpanPercent')},ensure_ascii=False))
