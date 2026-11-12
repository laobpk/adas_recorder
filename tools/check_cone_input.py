import av,cv2,numpy as np,json,subprocess,os
from pathlib import Path
p=Path('reports/20261104_cone_input');video=av.open('../20261103_073507/camera.mp4');stream=video.streams.video[0];video.seek(int(2204/float(stream.time_base)),stream=stream,backward=True)
for f in video.decode(stream):
 if float(f.pts*stream.time_base)>=2204:rgb=f.to_ndarray(format='rgb24');break
video.close();rng=np.random.default_rng(1104);results=[]
for name,image in [('road1280',rgb),('road640',cv2.resize(rgb,(640,360))),('tall',np.rot90(rgb).copy()),('odd',rng.integers(0,256,(359,641,3),dtype=np.uint8)),('small',rng.integers(0,256,(3,7,3),dtype=np.uint8))]:
 h,w=image.shape[:2];image.tofile(p/(name+'.rgb'));subprocess.run([str(Path(os.environ['JAVA_HOME'])/'bin/java.exe'),'-cp',str(p/'java'),'com.example.adasrecorder.ConeInputCheck',str(p/(name+'.rgb')),str(w),str(h),str(p/(name+'.f32'))],check=True)
 scale=min(416/w,416/h);nw,nh=round(w*scale),round(h*scale);left,top=round((416-nw)/2-.1),round((416-nh)/2-.1);expected=np.full((416,416,3),114,np.uint8);expected[top:top+nh,left:left+nw]=cv2.resize(image,(nw,nh));actual=np.fromfile(p/(name+'.f32'),dtype='<f4').reshape(3,416,416).transpose(1,2,0);values=np.rint(actual*255).astype(int);delta=np.abs(values-expected.astype(int));assert delta.max()<=1
 padding=np.ones((416,416),bool);padding[top:top+nh,left:left+nw]=False;assert np.all(values[padding]==114)
 results.append(dict(name=name,width=w,height=h,maxChannelDifference=int(delta.max()),differentChannels=int(np.count_nonzero(delta)),channels=int(delta.size),paddingExact=True))
(p/'comparison.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(results))
