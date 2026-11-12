"""Frozen day/night/occlusion local boundary-pair experiment."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
import av
from PIL import Image,ImageDraw
from lane_relation import describe
from causal_frames import CausalFrames
from perception import signature,write_json


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('--shape-gate',action='store_true');args=p.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    project=Path(__file__).resolve().parents[2];root=project.parent;args.output.mkdir(parents=True)
    summaries=[]
    for name,relative in [('day','20261025_combined_scene/combined.json'),('night','20261026_attention_expansion/night.json'),('occlusion','20261026_attention_expansion/occlusion.json')]:
        path=project/'reports'/relative;run=json.loads(path.read_text(encoding='utf-8'))
        assert signature(root/run['sessionId'])==run['sourceSignature']
        selector=CausalFrames(run,max_age_seconds=.3);rows=[];counts=Counter()
        for f in run['frames']:
            r=describe(selector.select(f['time'],session_id=run['sessionId'],source_signature=run['sourceSignature']),shape_gate=args.shape_gate)
            assert len(r['items'])==len(f['objects'])
            counts.update(i['relation'] for i in r['items']);rows.append(r)
        # Three predefined time positions, not selected by success.
        indexes=sorted(set([0,len(rows)//2,len(rows)-1]));tiles=[]
        with av.open(str(root/run['sessionId']/'camera.mp4')) as container:
            stream=container.streams.video[0];zero=float((stream.start_time or 0)*stream.time_base)
            for index in indexes:
                target=run['frames'][index]['time'];container.seek(int((target+zero)/stream.time_base),stream=stream,backward=True)
                for frame in container.decode(video=0):
                    if frame.pts is None:continue
                    t=float(frame.pts*frame.time_base)-zero
                    if t<target-1e-6:continue
                    assert abs(t-target)<1e-6
                    image=frame.to_image();draw=ImageDraw.Draw(image)
                    for poly in run['frames'][index]['lanes']:
                        draw.line([(x*1280,y*720) for x,y in poly]+[(poly[0][0]*1280,poly[0][1]*720)],fill='#00dddd',width=2)
                    for item,obj in zip(rows[index]['items'],run['frames'][index]['objects']):
                        a,b,c,d=obj['box'];color='#aaaaaa' if item['relation']=='unknown' else '#ffb300'
                        draw.rectangle((a*1280,b*720,c*1280,d*720),outline=color,width=3)
                        if 'pair' in item:
                            pair=item['pair'];draw.line((pair['left']*1280,pair['y']*720,pair['right']*1280,pair['y']*720),fill='#ff00ff',width=3)
                    image.thumbnail((640,360));tile=Image.new('RGB',(640,390),'#202020');tile.paste(image)
                    ImageDraw.Draw(tile).text((8,368),f'{name} {target:.3f}s | local pair evidence; NOT ego lane',fill='white');tiles.append(tile);break
                else:raise ValueError('Frame missing')
        sheet=Image.new('RGB',(640,len(tiles)*390),'#202020')
        for i,tile in enumerate(tiles):sheet.paste(tile,(0,i*390))
        sheet.save(args.output/f'{name}-preview.jpg',quality=92)
        assert signature(root/run['sessionId'])==run['sourceSignature']
        summary=dict(scene=name,frames=len(rows),observations=sum(counts.values()),relations=dict(counts),shapeGate=args.shape_gate)
        write_json(args.output/f'{name}.json',dict(summary=summary,sourceSha256=hashlib.sha256(path.read_bytes()).hexdigest(),parentRunId=run['id'],frames=rows))
        summaries.append(summary)
    write_json(args.output/'summary.json',summaries);print(json.dumps(summaries))

if __name__=='__main__':main()
