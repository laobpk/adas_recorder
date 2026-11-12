"""Compare frozen candidates on shared development observations, not accuracy truth."""
import hashlib,json
from pathlib import Path
import cv2,numpy as np

OUT=Path(__file__).resolve().parent
REPORTS=OUT.parent
cv2.setNumThreads(2)
paths={'old':REPORTS/'20261025_calibration_173245/classic_diagnostic_fit.json',
       'new':REPORTS/'20261025_calibration_refine/results.json'}
fits={k:json.loads(p.read_text(encoding='utf-8')) for k,p in paths.items()}
fits['new']=fits['new']['fit']
board=np.zeros((54,3),np.float32);board[:,:2]=np.mgrid[0:9,0:6].T.reshape(-1,2)*.0249
datasets={'old35':np.load(REPORTS/'20261025_calibration_173245/classic_points.npz')['points'],
          'new18':np.load(REPORTS/'20261025_calibration_refine/selected_points.npz')['points']}
results={}
for name,points in datasets.items():
    rows=[]
    for index,p in enumerate(points):
        center=p.reshape(-1,2).mean(axis=0)
        row={'index':index,'center':center.tolist(),'cell':[min(2,int(center[0]/1280*3)),min(2,int(center[1]/720*3))]}
        for label,fit in fits.items():
            K=np.array(fit['cameraMatrix']);D=np.array(fit['distortionCoefficients'])
            ok,r,t=cv2.solvePnP(board,p,K,D)
            assert ok
            projected,_=cv2.projectPoints(board,r,t,K,D)
            row[label+'ErrorPx']=float(np.sqrt(np.mean(np.sum((p-projected)**2,axis=2))))
        rows.append(row)
    summary={}
    for label in fits:
        errors=[r[label+'ErrorPx'] for r in rows]
        summary[label]={'median':float(np.median(errors)),'max':max(errors),'p95':float(np.percentile(errors,95))}
    cells=[]
    for y in range(3):
        for x in range(3):
            local=[r for r in rows if r['cell']==[x,y]]
            cells.append({'cell':[x,y],'count':len(local),**{label+'Median':float(np.median([r[label+'ErrorPx'] for r in local])) if local else None for label in fits}})
    results[name]={'summary':summary,'cells':cells,'frames':rows}

# Pixel -> unit ray comparison uses each candidate's own K and distortion.
# All points are inside the original encoded 1280x720 image.
xx,yy=np.meshgrid(np.linspace(0,1279,65),np.linspace(0,719,37))
grid=np.stack([xx,yy],axis=-1).reshape(-1,1,2).astype(np.float64)
rays={}; roundtrip={}
for label,fit in fits.items():
    K=np.array(fit['cameraMatrix']);D=np.array(fit['distortionCoefficients'])
    norm=cv2.undistortPointsIter(grid,K,D,None,None,(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_MAX_ITER,100,1e-10)).reshape(-1,2)
    vec=np.column_stack([norm,np.ones(len(norm))]);rays[label]=vec/np.linalg.norm(vec,axis=1)[:,None]
    projected,_=cv2.projectPoints(vec,np.zeros(3),np.zeros(3),K,D)
    roundtrip[label]=float(np.max(np.linalg.norm(projected-grid,axis=2)))
    assert roundtrip[label]<.001
angle=np.degrees(np.arccos(np.clip(np.sum(rays['old']*rays['new'],axis=1),-1,1))).reshape(xx.shape)
assert np.isfinite(angle).all()
center=(xx>=1280/3)&(xx<2560/3)&(yy>=240)&(yy<480)
ray_summary={'medianDegrees':float(np.median(angle)),'maxDegrees':float(angle.max()),'centerMedianDegrees':float(np.median(angle[center])),
 'note':'Difference between models, not measured ray error.'}
heat=cv2.applyColorMap(np.uint8(angle/angle.max()*255),cv2.COLORMAP_TURBO)
heat=cv2.resize(heat,(1040,592),interpolation=cv2.INTER_NEAREST)
canvas=np.full((652,1040,3),245,np.uint8);canvas[60:]=heat
cv2.putText(canvas,f"Old/new ray difference: 0 to {angle.max():.2f} deg (not accuracy)",(12,35),cv2.FONT_HERSHEY_SIMPLEX,.65,(0,0,0),2)
cv2.imwrite(str(OUT/'ray_difference.png'),canvas)
result={'purpose':'development diagnosis only','candidateHashes':{k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()},'datasets':results,'rayDifference':ray_summary,'rayRoundtripMaxPx':roundtrip,'intrinsicsRefitted':False,'published':False}
(OUT/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({'datasets':{k:v['summary'] for k,v in results.items()},'rayDifference':ray_summary,'newCells':results['new18']['cells']}))
