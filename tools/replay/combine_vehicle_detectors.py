"""Combine YOLOP vehicles with YOLOX nonvehicles without cross-model score fusion."""
import argparse
import copy
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from perception import write_json

REPLACED_CLASSES={2,5,6,7}


def combine(vehicles, general):
    for key in ('sessionId','sourceSignature','imageSize','params'):
        if vehicles[key]!=general[key]:raise ValueError(f'Mismatched {key}')
    if vehicles['status']!='complete' or general['status']!='complete':raise ValueError('Complete runs required')
    if vehicles.get('detectorVariant',{}).get('model')!='yolop-640.onnx':raise ValueError('YOLOP vehicle run required')
    if len(vehicles['frames'])!=len(general['frames']):raise ValueError('Different frame counts')
    if vehicles['modelSha256']['yolop-640.onnx']!=general['modelSha256']['yolop-640.onnx']:raise ValueError('YOLOP hash differs')
    result=copy.deepcopy(vehicles)
    result.update(id=str(uuid.uuid4()),createdAt=datetime.now(timezone.utc).isoformat(),
                  model='YOLOP vehicles + YOLOX nonvehicles (experimental)',elapsedSeconds=None,
                  modelSha256=dict(general['modelSha256']),parents=[vehicles['id'],general['id']],
                  detectorVariant={'model':'hybrid-yolop-yolox','scope':'full_sampled_interval',
                                   'vehicles':'YOLOP grouped car/bus/truck/train',
                                   'nonvehicles':'YOLOX raw classes excluding 2/5/6/7; signals unverified',
                                   'scorePolicy':'No score averaging or calibration across models'})
    for output,v,g in zip(result['frames'],vehicles['frames'],general['frames']):
        if abs(v['time']-g['time'])>1e-6:raise ValueError('Frame timestamp mismatch')
        if any(o['classId']!=2 for o in v['objects']):raise ValueError('Unexpected YOLOP class mapping')
        output['objects']=[dict(copy.deepcopy(o),detectorSource='yolop_vehicle') for o in v['objects']]
        output['objects'] += [dict(copy.deepcopy(o),detectorSource='yolox_nonvehicle') for o in g['objects'] if o['classId'] not in REPLACED_CLASSES]
    result['objectCount']=sum(len(f['objects']) for f in result['frames'])
    result['processedFrames']=len(result['frames'])
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vehicles',type=Path);parser.add_argument('general',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Output exists')
    result=combine(*(json.loads(p.read_text(encoding='utf-8')) for p in (args.vehicles,args.general)))
    write_json(args.output,result)
    print(json.dumps({'id':result['id'],'frames':result['processedFrames'],'objects':result['objectCount']}))


if __name__=='__main__':main()
