import json
from pathlib import Path
import av, cv2, numpy as np
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
cv2.setNumThreads(2)
rows=[]
points=[]
target=0
with av.open(str(ROOT/'20261025_173245/camera.mp4')) as c:
    for f in c.decode(video=0):
        t=float(f.time)
        if t<target: continue
        target+=2
        im=f.to_ndarray(format='bgr24')
        gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
        found,corners=cv2.findChessboardCorners(gray,(9,6),cv2.CALIB_CB_ADAPTIVE_THRESH|cv2.CALIB_CB_NORMALIZE_IMAGE)
        if found:
            corners=cv2.cornerSubPix(gray,corners,(5,5),(-1,-1),(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_MAX_ITER,30,.01))
            if not any(min(float(np.sqrt(np.mean((corners-p)**2))),float(np.sqrt(np.mean((corners[::-1]-p)**2))))<3 for p in points):
                points.append(corners.copy())
            cv2.drawChessboardCorners(im,(9,6),corners,True)
            cv2.imwrite(str(OUT/f'classic_{t:.2f}.jpg'),im)
        rows.append({'time':t,'classicFound':bool(found)})
(OUT/'alternative.json').write_text(json.dumps(rows,indent=2))
np.savez(OUT/'classic_points.npz',points=np.array(points))
print(json.dumps({'sampled':len(rows),'classicDetected':sum(r['classicFound'] for r in rows),'times':[r['time'] for r in rows if r['classicFound']]}))
