"""Dense PC mask support for sparse mobile candidates; retain measurements only."""
from pathlib import Path
import json,hashlib
import numpy as np
import onnxruntime as ort
from PIL import Image
from perception import letterbox
ROOT=Path(__file__).resolve().parents[2]
def measure(mask,line,radius=2):
 h,w=mask.shape;observations=[]
 for y in range(int(np.ceil(line['yMin']*h)),min(h,int(np.floor(line['yMax']*h))+1)):
  x=int(round((line['slope']*y/h+line['intercept'])*w))
  observations.append(bool(mask[y,max(0,x-radius):min(w,x+radius+1)].any()) if 0<=x<w else False)
 longest=current=0
 for value in observations:
  current=0 if value else current+1;longest=max(longest,current)
 return dict(sampledRows=len(observations),supportedRows=sum(observations),fraction=sum(observations)/len(observations) if observations else None,longestUnsupportedRows=longest,maskHeight=h,radiusPixels=radius)
def main():
 folder=ROOT/'reports/20261106_commute';records=json.loads((folder/'lane-candidates/results.json').read_text());model=ROOT/'tools/replay/models/yolop-640.onnx'
 opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
 engine=ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider']);results=[]
 for r in records:
  path=folder/f"lane-review/{r['requested']}-raw.png";rgb=np.array(Image.open(path).convert('RGB'));im,tr=letterbox(rgb,True)
  x=(im/255-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
  raw=engine.run(['lane_line_seg'],{engine.get_inputs()[0].name:np.ascontiguousarray(x.transpose(2,0,1)[None])})[0]
  _,left,top,w,h=tr;mask=(raw[0,1,top:top+h,left:left+w]>raw[0,0,top:top+h,left:left+w])
  lines=[dict(candidate=i,line=line,support=measure(mask,line)) for i,line in enumerate(r['candidates'])]
  results.append(dict(requested=r['requested'],sourceSeconds=r['sourceSeconds'],rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(),candidates=lines))
 report=dict(scope='PC RGB model mask supporting mobile sparse-row candidate geometry; not equivalent to phone YUV inference, not truth or a filter',modelSha256=hashlib.sha256(model.read_bytes()).hexdigest(),frames=results)
 (folder/'lane-candidates/dense-support.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 for r in results:print(r['requested'],[(x['candidate'],round(x['support']['fraction'],3),x['support']['longestUnsupportedRows']) for x in r['candidates']])
if __name__=='__main__':main()
