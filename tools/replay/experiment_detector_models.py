"""Compare YOLOX model and channel-order variants on frozen annotated images."""
import argparse
import copy
import hashlib
import json
import time
import uuid
from pathlib import Path

from audit_fusion_errors import filter_supplemental, classify
from evaluate_vehicles import evaluate
from experiment_crop import crop_bounds, remap
from experiment_fusion import fuse
from perception import MODELS, letterbox, normalized_boxes, signature, write_json


class Detector:
    def __init__(self, path):
        import numpy as np
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path), options, providers=['CPUExecutionProvider'])
        if self.session.get_inputs()[0].shape != [1,3,640,640]:
            raise ValueError('Unexpected detector input')
        grids, strides = [], []
        for stride in (8,16,32):
            yy,xx = np.meshgrid(np.arange(640//stride),np.arange(640//stride),indexing='ij')
            grid = np.stack([xx,yy],axis=-1).reshape(-1,2)
            grids.append(grid)
            strides.append(np.full((len(grid),1),stride))
        self.grid,self.strides = np.concatenate(grids),np.concatenate(strides)
        self.sha = hashlib.sha256(path.read_bytes()).hexdigest()

    def infer(self, rgb, order, threshold):
        import numpy as np
        if order not in ('RGB','BGR'):
            raise ValueError('Unsupported channel order')
        source = rgb if order == 'RGB' else rgb[:,:,::-1]
        image,transform = letterbox(source,False)
        raw = self.session.run(None,{self.session.get_inputs()[0].name: np.ascontiguousarray(image.transpose(2,0,1)[None])})[0][0]
        if raw.shape != (8400,85):
            raise ValueError('Unexpected undecoded detector output')
        boxes = raw[:,:4].copy()
        boxes[:,:2] = (boxes[:,:2]+self.grid)*self.strides
        boxes[:,2:] = np.exp(np.clip(boxes[:,2:],-20,20))*self.strides
        return normalized_boxes(boxes, raw[:,4]*np.max(raw[:,5:],axis=1), np.argmax(raw[:,5:],axis=1),
                                (rgb.shape[1],rgb.shape[0]),transform,threshold)


def main():
    import numpy as np
    from PIL import Image,ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--sizes', nargs='+', choices=('s','m'), default=['s','m'])
    args = parser.parse_args()
    for size in args.sizes:
        path = MODELS/('yolox.onnx' if size=='s' else 'yolox_m.onnx')
        if not path.is_file():
            raise ValueError(f'Model missing: {path}; download completely before running')
    args.output.mkdir(parents=True,exist_ok=False)
    project = args.workspace/'adas-recorder'
    annotation = project/'reports/20261018_vehicle_eval/annotations.json'
    data = annotation.read_bytes()
    dataset = json.loads(data)
    write_json(args.output/'annotation-snapshot.json',dataset)
    images = {}
    for sample in dataset['samples']:
        if sample['status'] != 'confirmed':
            continue
        path = project/'reports/20261018_vehicle_eval'/sample['image']
        if hashlib.sha256(path.read_bytes()).hexdigest() != sample['imageSha256']:
            raise ValueError('Image hash changed')
        images[sample['id']] = np.asarray(Image.open(path).convert('RGB'))
    baseline,old = {},{}
    for scene in ('day','night'):
        run = json.loads((project/f'reports/20261018_crop/{scene}-fusion.json').read_text(encoding='utf-8'))
        sid = run['sessionId']
        old[sid] = filter_supplemental(run,.45)
        baseline[sid] = json.loads((args.workspace/'.adas-analysis/perception'/sid/(run['parentRunId']+'.json')).read_text(encoding='utf-8'))
        if signature(args.workspace/sid) != run['sourceSignature']:
            raise ValueError('Source changed')
    methods = {'old_fusion':old,'old_full':baseline}
    timings,hashes,reproduction = {},{},[]
    for size,filename in [('s','yolox.onnx'),('m','yolox_m.onnx')]:
        if size not in args.sizes:
            continue
        engine = Detector(MODELS/filename)
        hashes[filename] = engine.sha
        for order in ('RGB','BGR'):
            name = f'{size}_{order}'
            full_runs,fused_runs = {},{}
            begun = time.monotonic()
            for sid,base in baseline.items():
                samples = [s for s in dataset['samples'] if s['sessionId']==sid and s['status']=='confirmed']
                full = copy.deepcopy(base)
                full.update(id=str(uuid.uuid4()),parentRunId=base['id'],frames=[],processedFrames=len(samples),
                            detectorVariant={'model':filename,'inputOrder':order,'scope':'annotated_frames_only'})
                full['modelSha256'] = dict(base['modelSha256'], **{'yolox.onnx':engine.sha})
                for sample in samples:
                    source = next(f for f in base['frames'] if abs(f['time']-sample['time'])<1e-6)
                    objects = engine.infer(images[sample['id']],order,base['params']['threshold'])
                    full['frames'].append(dict(copy.deepcopy(source),objects=objects))
                    if size=='s' and order=='RGB':
                        reproduction.append({'sample':sample['id'],'identical':objects==source['objects']})
                full['objectCount'] = sum(len(f['objects']) for f in full['frames'])
                crop = copy.deepcopy(full)
                roi = [.25,.30,.75,.80]
                bounds = crop_bounds(roi,*base['imageSize'])
                crop.update(id=str(uuid.uuid4()),parentRunId=full['id'],experiment={'kind':'crop_only','roi':roi,'pixelBounds':list(bounds)})
                x1,y1,x2,y2 = bounds
                for sample,frame in zip(samples,crop['frames']):
                    objects = engine.infer(images[sample['id']][y1:y2,x1:x2],order,base['params']['threshold'])
                    frame['objects'] = remap(objects,bounds,*base['imageSize'])
                fused = filter_supplemental(fuse(full,crop),.45)
                fused['experiment']['scope'] = 'annotated_frames_only'
                full_runs[sid],fused_runs[sid] = full,fused
                write_json(args.output/f'{name}-{sid}-full.json',full)
                write_json(args.output/f'{name}-{sid}-fusion.json',fused)
            timings[name] = time.monotonic()-begun
            methods[name+'_full'],methods[name+'_fusion'] = full_runs,fused_runs
            print(f'{name}: full+crop 12 frames in {timings[name]:.2f}s',flush=True)
    if not all(r['identical'] for r in reproduction):
        raise ValueError(f'Existing RGB baseline reproduction failed: {reproduction}')
    scores = {}
    for name,runs in methods.items():
        scores[name] = evaluate(dataset,runs)
        scores[name]['groups'] = {group:evaluate(dict(dataset,samples=[s for s in dataset['samples'] if s['id'].startswith(group)]),runs) for group in ('day','night')}
    write_json(args.output/'scores.json',{'annotationSha256':hashlib.sha256(data).hexdigest(),'methods':scores,
        'secondsFullPlusCrop12Frames':timings,'modelSha256':hashes,'reproduction':reproduction})
    for sample in dataset['samples']:
        if sample['id'] not in images:
            continue
        source = Image.fromarray(images[sample['id']])
        w,h = source.size
        sheet = Image.new('RGB',(w*2,h+30),'#111111')
        comparison = 'm_BGR_fusion' if 'm' in args.sizes else 's_BGR_fusion'
        for column,name in enumerate(('old_fusion',comparison)):
            frame = next(f for f in methods[name][sample['sessionId']]['frames'] if abs(f['time']-sample['time'])<1e-6)
            panel = source.copy()
            draw = ImageDraw.Draw(panel)
            for obj in sample['objects']:
                draw.rectangle(tuple(v*(w if i%2==0 else h) for i,v in enumerate(obj['box'])),outline='#33ee88',width=2)
            for obj in classify(sample['objects'],[o for o in frame['objects'] if o['classId'] in (2,5,7)]):
                draw.rectangle(tuple(v*(w if i%2==0 else h) for i,v in enumerate(obj['box'])),outline='#40bbff' if obj['category']=='matched' else '#ff4055',width=2)
            sheet.paste(panel,(w*column,30))
            ImageDraw.Draw(sheet).text((w*column+8,8),f'{sample["id"]} | {name} | green: human; blue: matched; red: unmatched',fill='white')
        sheet.save(args.output/(sample['id']+'-compare.jpg'),quality=94)
    print(json.dumps({name:{k:s[k] for k in ('tp','fp','fn','precision','recall')} for name,s in scores.items()},indent=2))


if __name__ == '__main__':
    main()
