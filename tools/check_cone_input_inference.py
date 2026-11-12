import sys,json,cv2,numpy as np
from pathlib import Path
sys.path.insert(0,'tools/replay');from experiment_cones import ConeDetector
p=Path('reports/20261104_cone_input');engine=ConeDetector(Path('tools/replay/models/coneslayer-experiment/coneslayer-simplified.onnx'));results=[]
for name,w,h in [('road1280',1280,720),('road640',640,360)]:
 image=np.fromfile(p/(name+'.rgb'),dtype=np.uint8).reshape(h,w,3);expected=engine.infer(image);tensor=np.fromfile(p/(name+'.f32'),dtype='<f4').reshape(1,3,416,416);raw=engine.session.run(['output'],{'images':tensor})[0][0];scores=raw[:,4]*raw[:,5];ids=np.flatnonzero(scores>=.54);b=raw[ids,:4].copy();b[:,:2]-=b[:,2:]/2;keep=cv2.dnn.NMSBoxes(b.tolist(),scores[ids].tolist(),.54,.5);scale=min(416/w,416/h);left=round((416-round(w*scale))/2-.1);top=round((416-round(h*scale))/2-.1);actual=[]
 for k in np.asarray(keep).reshape(-1):
  x,y,bw,bh=b[k];box=[max(0,(x-left)/scale/w),max(0,(y-top)/scale/h),min(1,(x+bw-left)/scale/w),min(1,(y+bh-top)/scale/h)]
  if box[2]>box[0] and box[3]>box[1]:actual.append({'box':[float(v) for v in box],'score':float(scores[ids[k]])})
 # Pair by sorted horizontal center, not potentially changing confidence order.
 key=lambda o:(o['box'][0]+o['box'][2])/2
 a=sorted(actual,key=key);e=sorted(expected,key=key);assert len(a)==len(e)
 coordinate=max(abs(v-u) for x,y in zip(a,e) for v,u in zip(x['box'],y['box']));score=max(abs(x['score']-y['score']) for x,y in zip(a,e));results.append(dict(name=name,pc=e,javaInput=a,maxNormalizedCoordinateDifference=coordinate,maxScoreDifference=score))
(p/'inference-comparison.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print([(r['name'],len(r['pc']),r['maxNormalizedCoordinateDifference'],r['maxScoreDifference']) for r in results])
