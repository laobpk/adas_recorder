"""Build explicit opt-in replay by adding cone candidates to a frozen baseline."""
import argparse,copy,hashlib,json,time,uuid
from pathlib import Path
import av
from experiment_cones import ConeDetector
from cone_vehicle_evidence import assess
from perception import write_json,signature

def main():
    ap=argparse.ArgumentParser();ap.add_argument('workspace',type=Path);ap.add_argument('baseline',type=Path);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    base=json.loads(a.baseline.read_text(encoding='utf-8'));folder=a.workspace/base['sessionId']
    if base['sourceSignature']!=signature(folder):raise ValueError('Stale baseline')
    model=Path(__file__).parent/'models/coneslayer-experiment/coneslayer-simplified.onnx'
    sha=hashlib.sha256(model.read_bytes()).hexdigest();engine=ConeDetector(model);out=copy.deepcopy(base)
    out.update(id=str(uuid.uuid5(uuid.NAMESPACE_URL,base['id']+sha+'cone-v2-overlap')),parentRunId=base['id'],displayName='施工锥桶 · 车辆重叠提示',explicitSelectionOnly=True,readOnlyExperiment=True,model=base['model']+' + Coneslayer experimental')
    out['modelSha256']['coneslayer-simplified.onnx']=sha
    out['analysisCoverage']['cones']='experimental requested samples; no clearance inference'
    out['conePolicy']=dict(classId=1001,threshold=.54,nmsIoU=.5,scope='orange cone candidates; not all barriers',phoneDeployed=False)
    c=av.open(str(folder/'camera.mp4'));s=c.streams.video[0];validation=[]
    for f in out['frames']:
        target=f['time'];c.seek(int(max(0,target-.1)/float(s.time_base)),stream=s,backward=True);best=None;delta=float('inf')
        for frame in c.decode(s):
            t=float(frame.pts*s.time_base)
            if abs(t-target)<delta:best=frame;delta=abs(t-target)
            if t>target+.05:break
        if delta>.001:raise ValueError('Frame mismatch')
        start=time.perf_counter();cones=engine.infer(best.to_ndarray(format='rgb24'));elapsed=(time.perf_counter()-start)*1000
        evidence=[assess(o['box'],f['objects']) for o in cones]
        f['objects'] += [dict(o,classId=1001,label='锥桶候选',displayLabel='锥桶候选 · 车辆重叠' if e['status']=='vehicle_overlap' else '锥桶候选',vehicleOverlapEvidence=e,detectorSource='coneslayer_experiment',reason='实验候选，未确认通行范围') for o,e in zip(cones,evidence)]
        validation.append(dict(time=target,cones=len(cones),pipelineMs=elapsed,ptsErrorMs=delta*1000))
    out['objectCount']=sum(len(f['objects']) for f in out['frames']);out.pop('timing',None);out.pop('elapsedSeconds',None)
    # Baseline timings are not timings of this combined replay.
    out['status']='complete';out['coneValidation']=validation
    dest=a.workspace/'.adas-analysis/perception'/base['sessionId'];write_json(dest/(out['id']+'.json'),out)
    write_json(dest/(out['id']+'.meta.json'),{k:v for k,v in out.items() if k not in ('frames','coneValidation')})
    a.output.mkdir(parents=True,exist_ok=True);write_json(a.output/'registered.json',dict(id=out['id'],validation=validation,modelSha256=sha))
    assert len(out['frames'])==len(base['frames'])
    for before,after in zip(base['frames'],out['frames']):
        assert after['objects'][:len(before['objects'])]==before['objects']
        assert {k:v for k,v in after.items() if k!='objects'}=={k:v for k,v in before.items() if k!='objects'}
    print(out['id'])
if __name__=='__main__':main()
