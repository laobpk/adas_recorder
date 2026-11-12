"""Generate an additive attention sidecar and visual contact sheet."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from attention_context import describe
from causal_frames import CausalFrames
from experiment_yolop_objects import Detector
from perception import letterbox, signature, write_json


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    if args.output.exists():raise ValueError('Output directory exists')
    project=Path(__file__).resolve().parents[2]
    source=project/'reports/20261025_dual_sign_window/scan'
    baseline=project/'reports/20261025_combined_scene/combined.json'
    read=lambda path:json.loads(path.read_text(encoding='utf-8'))
    run,manifest=read(baseline),read(source/'frames.json')
    assert signature(project.parent/run['sessionId'])==run['sourceSignature']==manifest['sourceSignature']
    assert len(run['frames'])==len(manifest['frames'])
    selector=CausalFrames(run,max_age_seconds=.3)
    detector=Detector()
    assert detector.sha==run['modelSha256']['yolop-640.onnx']
    rows=[];tiles=[];counts=Counter()
    args.output.mkdir(parents=True)
    colors={'center_road_candidate':'#ffb300','other_road_candidate':'#00bfff','unknown':'#c5c5c5'}
    for index,(frame,entry) in enumerate(zip(run['frames'],manifest['frames'])):
        path=source/entry['image']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['imageSha256']
        assert frame['time']==entry['actualTime']
        with Image.open(path) as original:image=original.convert('RGB')
        rgb=np.asarray(image)
        tensor,tr=letterbox(rgb,True)
        tensor=(tensor/255-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
        raw=detector.session.run(['drive_area_seg'],{detector.session.get_inputs()[0].name:np.ascontiguousarray(tensor.transpose(2,0,1)[None])})[0]
        assert raw.shape==(1,2,640,640) and np.isfinite(raw).all()
        _,left,top,w,h=tr
        mask=(raw[0,1,top:top+h,left:left+w]>raw[0,0,top:top+h,left:left+w]).astype(np.uint8)
        selected=selector.select(frame['time'],session_id=run['sessionId'],source_signature=run['sourceSignature'])
        result=describe(selected,dict(time=frame['time'],data=mask))
        assert len(result['items'])==len(frame['objects'])
        maskname=f'mask-{index:02}.png';Image.fromarray(mask*255).save(args.output/maskname)
        result.update(imageSha256=entry['imageSha256'],maskFile=maskname,
            maskSha256=hashlib.sha256((args.output/maskname).read_bytes()).hexdigest())
        rows.append(result);draw=ImageDraw.Draw(image)
        for item,obj in zip(result['items'],frame['objects']):
            counts[item['status']]+=1
            a,b,c,d=obj['box'];color=colors[item['status']]
            draw.rectangle((a*1280,b*720,c*1280,d*720),outline=color,width=3)
            draw.text((a*1280,max(0,b*720-14)),str(item['objectIndex']),fill=color)
        image.thumbnail((640,360));tile=Image.new('RGB',(640,390),'#202020');tile.paste(image)
        ImageDraw.Draw(tile).text((8,368),f"{frame['time']:.3f}s | amber=center+road, blue=other+road, gray=unknown",fill='white')
        tiles.append(tile)
    sheet=Image.new('RGB',(1280,390*3),'#202020')
    for k,i in enumerate((0,2,4,6,8,12)):sheet.paste(tiles[i],((k%2)*640,(k//2)*390))
    sheet.save(args.output/'preview.jpg',quality=92)
    assert signature(project.parent/run['sessionId'])==run['sourceSignature']
    write_json(args.output/'attention.json',dict(schemaVersion=1,parentRunId=run['id'],sessionId=run['sessionId'],
        sourceSignature=run['sourceSignature'],baselineSha256=hashlib.sha256(baseline.read_bytes()).hexdigest(),
        modelSha256=detector.sha,counts=dict(counts),frames=rows,
        limitations='Image center not ego lane; mask overlap not true ground contact; no distance, collision or control; no objects removed'))
    print(json.dumps(dict(frames=len(rows),counts=dict(counts))))


if __name__=='__main__':main()
