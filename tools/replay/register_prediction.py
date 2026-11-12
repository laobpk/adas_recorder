"""Publish a completed offline candidate to the replay result list."""
import argparse
import json
from pathlib import Path

from perception import is_uuid, output_dir, signature, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('--label',required=True)
    args = parser.parse_args()
    record = json.loads(args.candidate.read_text(encoding='utf-8'))
    sid = record['sessionId']
    folder = (args.root/sid).resolve()
    if folder.parent != args.root.resolve() or not folder.is_dir():
        raise ValueError('Invalid session path')
    if not is_uuid(record['id']) or record['status'] != 'complete' or record['sourceSignature'] != signature(folder):
        raise ValueError('Invalid or stale candidate')
    if len(record['frames']) != record['processedFrames']:
        raise ValueError('Incomplete candidate frame count')
    output = output_dir(args.root,sid)
    path = output/(record['id']+'.json')
    meta = output/(record['id']+'.meta.json')
    if path.exists() or meta.exists():
        raise ValueError('Result already registered')
    record['displayName'] = args.label
    write_json(path,record)
    write_json(meta,{k:v for k,v in record.items() if k!='frames'})
    print(json.dumps({'id':record['id'],'label':args.label,'frames':len(record['frames'])},ensure_ascii=False))


if __name__ == '__main__':
    main()
