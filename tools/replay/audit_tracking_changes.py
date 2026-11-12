"""Diagnostic crops and cross-run ID disagreements, never identity ground truth."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from compare_tracking_rates import compare


def audit(dense, sparse, dt, st):
    comparison=compare(dense,sparse,dt,st)
    lookup={f['time']:row for f,row in zip(dense['frames'],dt['frames'])}
    forward,reverse=defaultdict(Counter),defaultdict(Counter)
    for frame,row in zip(sparse['frames'],st['frames']):
        ids={v['objectIndex']:v['trackId'] for v in lookup[frame['time']]['vehicles']}
        for vehicle in row['vehicles']:
            a,b=ids[vehicle['objectIndex']],vehicle['trackId']
            if a and b:
                forward[b][a]+=1
                reverse[a][b]+=1
    def conflicts(mapping):
        return [{'trackId':key,'otherIds':dict(counts),'sharedObservations':sum(counts.values())}
                for key,counts in sorted(mapping.items()) if len(counts)>1]
    regressions=[c for c in comparison['changes'] if c['sparseTrackId'] and not c['denseTrackId']]
    gains=[c for c in comparison['changes'] if c['denseTrackId'] and not c['sparseTrackId']]
    w=dense['imageSize'][0]
    return {'scope':'Cross-run disagreement, not true ID switches; all crops unverified',
            'counts':comparison['counts'],
            'regressions':regressions,
            'regressionWidthBuckets':{'under32':sum((c['box'][2]-c['box'][0])*w<32 for c in regressions),
                                      'atLeast32':sum((c['box'][2]-c['box'][0])*w>=32 for c in regressions)},
            'gains':gains,'sparseIdToMultipleDenseIds':conflicts(forward),
            'denseIdToMultipleSparseIds':conflicts(reverse)}


def main():
    import av
    from PIL import Image,ImageDraw
    from mine_perception_cases import extract
    from perception import signature,write_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('experiment',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    paths=[args.experiment/name for name in ('dense.json','sparse.json','dense-tracks.json','sparse-tracks.json')]
    raw=[p.read_bytes() for p in paths]
    dense,sparse,dt,st=[json.loads(r) for r in raw]
    for i,side in enumerate((dt,st)):
        if side['inputJsonSha256']!=hashlib.sha256(raw[i]).hexdigest():raise ValueError('Input hash mismatch')
    folder=(args.root/dense['sessionId']).resolve()
    if folder.parent!=args.root.resolve() or signature(folder)!=dense['sourceSignature']:
        raise ValueError('Source changed')
    report=audit(dense,sparse,dt,st)
    report['inputHashes']=[hashlib.sha256(r).hexdigest() for r in raw]
    report['sourceSignature']=dense['sourceSignature']
    args.output.mkdir(parents=True)
    selected=[('regression',c) for c in report['regressions']]
    # Sample gains throughout time rather than only the first few seconds.
    gains=report['gains']
    selected += [('gain',gains[i]) for i in sorted({round(j*(len(gains)-1)/5) for j in range(6)})] if gains else []
    frame_lookup={f['time']:i for i,f in enumerate(dense['frames'])}
    samples=[]
    with av.open(str(folder/'camera.mp4')) as container:
        stream=container.streams.video[0]
        for number,(kind,case) in enumerate(selected,1):
            index=frame_lookup[case['time']]
            indices=[max(0,index-3),index,min(len(dense['frames'])-1,index+3)]
            sheet=Image.new('RGB',(960,490),'#171717')
            draw=ImageDraw.Draw(sheet)
            draw.text((8,6),f'{number:02d} {kind} {case["time"]:.3f}s | UNVERIFIED | fixed reference box, not a track',fill='white')
            contexts=[]
            for column,idx in enumerate(indices):
                frame=dense['frames'][idx]
                image,actual=extract(container,stream,frame['time'])
                if abs(actual-frame['time'])>1e-5:raise ValueError('Exact frame mismatch')
                w,h=image.size
                a,b,c,d=case['box']
                marked=image.copy()
                ImageDraw.Draw(marked).rectangle((a*w,b*h,c*w,d*h),outline='#ffdd50',width=2)
                sheet.paste(marked.resize((320,180)),(column*320,40))
                crop=image.crop((max(0,int(a*w)-40),max(0,int(b*h)-40),min(w,int(c*w)+40),min(h,int(d*h)+40)))
                crop.thumbnail((310,240))
                sheet.paste(crop,(column*320+(320-crop.width)//2,235))
                draw.text((column*320+8,25),f'{actual:.3f}s',fill='white')
                contexts.append({'frameIndex':idx,'time':actual})
            name=f'{number:02d}-{kind}.jpg'
            sheet.save(args.output/name,quality=94)
            samples.append(dict(case,kind=kind,image=name,contexts=contexts,groundTruth=False))
    report['visualSamples']=samples
    write_json(args.output/'audit.json',report)
    print(json.dumps({'regressions':len(report['regressions']),'widths':report['regressionWidthBuckets'],
                      'sparseToMultiple':len(report['sparseIdToMultipleDenseIds']),
                      'denseToMultiple':len(report['denseIdToMultipleSparseIds']),'sheets':len(samples)}))


if __name__=='__main__':main()
