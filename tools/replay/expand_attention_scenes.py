"""Frozen-policy night/occlusion regression and additive replay registration."""
import argparse
import copy
import hashlib
import json
import uuid
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import av
import numpy as np
from PIL import Image,ImageDraw
from attention_evidence import describe
from causal_frames import CausalFrames
from shared_perception import SharedEngine
from perception import letterbox,signature,write_json,output_dir


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    project=Path(__file__).resolve().parents[2];root=project.parent
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    review=read(project/'reports/20261024_occlusion_review/review.json')
    engine=SharedEngine();args.output.mkdir(parents=True)
    summaries=[]
    for name in ('night','occlusion'):
        baseline=project/f'reports/20261022_yolop_audit/hybrid-{ "night" if name=="night" else "day"}.json'
        original=read(baseline);run=copy.deepcopy(original)
        assert engine.model_info==run['modelSha256']
        assert signature(root/run['sessionId'])==run['sourceSignature']
        if name=='occlusion':
            run['frames']=[f for f in run['frames'] if review['beforeTime']<=f['time']<=review['afterTime']]
            assert len(run['frames'])==6
            run['params'].update(start=run['frames'][0]['time'],seconds=run['frames'][-1]['time']-run['frames'][0]['time']+.2)
        selector=CausalFrames(run,max_age_seconds=.3)
        run.update(id=str(uuid.uuid4()),parentRunId=original['id'],createdAt=datetime.now(timezone.utc).isoformat(),
            displayName='夜间位置与道路证据（实验）' if name=='night' else '遮挡片段位置与道路证据（实验）',
            attentionPolicy=dict(version=2,maxAgeSeconds=.3,selection='past_only'),
            processedFrames=len(run['frames']),objectCount=sum(len(f['objects']) for f in run['frames']))
        counts=Counter();positions=Counter();tiles=[];source_rows=[]
        with av.open(str(root/run['sessionId']/'camera.mp4')) as container:
            stream=container.streams.video[0];zero=float((stream.start_time or 0)*stream.time_base)
            container.seek(int((run['frames'][0]['time']+zero)/stream.time_base),stream=stream,backward=True)
            index=0
            for decoded in container.decode(video=0):
                if decoded.pts is None:continue
                t=float(decoded.pts*decoded.time_base)-zero;frame=run['frames'][index]
                if t<frame['time']-1e-6:continue
                assert abs(t-frame['time'])<1e-6,'Exact baseline frame absent'
                rgb=decoded.to_ndarray(format='rgb24')
                prediction=engine.infer(rgb,run['params'])
                for key in ('objects','lanes','lanePixelFraction'):
                    assert prediction[key]==frame[key],f'{name}:{index}:{key} changed'
                tensor,tr=letterbox(rgb,True)
                tensor=(tensor/255-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
                raw=engine.lanes.run(['drive_area_seg'],{engine.lanes.get_inputs()[0].name:np.ascontiguousarray(tensor.transpose(2,0,1)[None])})[0]
                assert raw.shape==(1,2,640,640) and np.isfinite(raw).all()
                _,left,top,w,h=tr;mask=(raw[0,1,top:top+h,left:left+w]>raw[0,0,top:top+h,left:left+w]).astype(np.uint8)
                selected=selector.select(frame['time'],session_id=run['sessionId'],source_signature=run['sourceSignature'])
                evidence=describe(selected,dict(time=frame['time'],data=mask))
                assert len(evidence['items'])==len(frame['objects'])
                frame['attentionEvidence']=evidence
                counts.update(i['roadSupport'] for i in evidence['items']);positions.update(i['imagePosition'] for i in evidence['items'])
                maskpath=args.output/f'{name}-mask-{index:03}.png';Image.fromarray(mask*255).save(maskpath)
                source_rows.append(dict(time=t,rgbSha256=hashlib.sha256(rgb.tobytes()).hexdigest(),maskFile=maskpath.name,maskSha256=hashlib.sha256(maskpath.read_bytes()).hexdigest()))
                if (name=='night' and index in (0,29,59,89,119,149)) or name=='occlusion':
                    im=Image.fromarray(rgb);draw=ImageDraw.Draw(im)
                    for item,obj in zip(evidence['items'],frame['objects']):
                        a,b,c,d=obj['box'];color='#ffb300' if item['imagePosition']=='center' else '#00bfff'
                        draw.rectangle((a*1280,b*720,c*1280,d*720),outline=color,width=3)
                    im.thumbnail((640,360));tile=Image.new('RGB',(640,390),'#202020');tile.paste(im)
                    ImageDraw.Draw(tile).text((8,368),f'{name} {t:.3f}s | image position only; NOT ego lane/risk',fill='white');tiles.append(tile)
                index+=1
                if index%30==0:print(f'{name}: {index} frames',flush=True)
                if index==len(run['frames']):break
            assert index==len(run['frames'])
        assert signature(root/run['sessionId'])==run['sourceSignature']
        sheet=Image.new('RGB',(1280,1170),'#202020')
        for k,tile in enumerate(tiles):sheet.paste(tile,((k%2)*640,(k//2)*390))
        sheet.save(args.output/f'{name}-preview.jpg',quality=92)
        summary=dict(name=name,runId=run['id'],sessionId=run['sessionId'],frames=len(run['frames']),observations=run['objectCount'],roadSupport=dict(counts),positions=dict(positions),baselineSha256=hashlib.sha256(baseline.read_bytes()).hexdigest(),exactSharedParity=True,sources=source_rows,visibility='occlusion_reported_not_per_frame_truth' if name=='occlusion' else 'night_existing_development_clip')
        write_json(args.output/f'{name}.json',run);write_json(args.output/f'{name}-audit.json',summary)
        destination=output_dir(root,run['sessionId']);write_json(destination/(run['id']+'.json'),run);write_json(destination/(run['id']+'.meta.json'),{k:v for k,v in run.items() if k!='frames'})
        summaries.append({k:v for k,v in summary.items() if k!='sources'})
    write_json(args.output/'summary.json',summaries);print(json.dumps(summaries))


if __name__=='__main__':main()
