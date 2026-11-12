"""Reuse frozen source images and masks; export independent evidence and preview."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from attention_evidence import describe
from causal_frames import CausalFrames
from perception import write_json,signature


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    project=Path(__file__).resolve().parents[2]
    read=lambda x:json.loads(x.read_text(encoding='utf-8'))
    old=project/'reports/20261026_attention_scene';source=project/'reports/20261025_dual_sign_window/scan'
    base=project/'reports/20261025_combined_scene/combined.json'
    run=read(base);previous=read(old/'attention.json');manifest=read(source/'frames.json')
    assert hashlib.sha256(base.read_bytes()).hexdigest()==previous['baselineSha256']
    assert signature(project.parent/run['sessionId'])==run['sourceSignature']
    assert len(run['frames'])==len(previous['frames'])==len(manifest['frames'])
    selector=CausalFrames(run,max_age_seconds=.3)
    args.output.mkdir(parents=True)
    counts=Counter();positions=Counter();rows=[];tiles=[]
    for i,(frame,prior,entry) in enumerate(zip(run['frames'],previous['frames'],manifest['frames'])):
        assert frame['time']==entry['actualTime']==prior['sourceTime']
        path=source/entry['image'];mp=old/prior['maskFile']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['imageSha256']
        assert hashlib.sha256(mp.read_bytes()).hexdigest()==prior['maskSha256']
        with Image.open(path) as im:image=im.convert('RGB')
        with Image.open(mp) as im:mask=(np.asarray(im)>0).astype(np.uint8)
        selection=selector.select(frame['time'],session_id=run['sessionId'],source_signature=run['sourceSignature'])
        result=describe(selection,dict(time=frame['time'],data=mask))
        assert len(result['items'])==len(frame['objects'])
        rows.append(result);draw=ImageDraw.Draw(image)
        for item,obj in zip(result['items'],frame['objects']):
            counts[item['roadSupport']]+=1;positions[item['imagePosition']]+=1
            color='#ffb300' if item['imagePosition']=='center' else '#00bfff'
            a,b,c,d=obj['box'];draw.rectangle((a*1280,b*720,c*1280,d*720),outline=color,width=3)
            label=f"{item['objectIndex']} {item['roadSupport']}"
            draw.text((a*1280,max(0,b*720-14)),label,fill=color)
        image.thumbnail((640,360));tile=Image.new('RGB',(640,390),'#202020');tile.paste(image)
        ImageDraw.Draw(tile).text((8,369),f"{frame['time']:.3f}s | amber=image center, blue=other; NOT lane/risk",fill='white')
        tiles.append(tile)
    sheet=Image.new('RGB',(1280,1170),'#202020')
    for k,i in enumerate((0,2,4,6,8,12)):sheet.paste(tiles[i],((k%2)*640,(k//2)*390))
    sheet.save(args.output/'preview.jpg',quality=92)
    assert signature(project.parent/run['sessionId'])==run['sourceSignature']
    write_json(args.output/'evidence.json',dict(schemaVersion=2,parentRunId=run['id'],
        baselineSha256=previous['baselineSha256'],maskEvidenceSha256=hashlib.sha256((old/'attention.json').read_bytes()).hexdigest(),
        positions=dict(positions),roadSupport=dict(counts),frames=rows))
    print(json.dumps(dict(positions=dict(positions),roadSupport=dict(counts))))


if __name__=='__main__':main()
