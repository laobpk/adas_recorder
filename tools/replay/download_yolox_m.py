"""Resume range-verified download of the pinned official YOLOX-M ONNX asset."""
import argparse
import concurrent.futures
import hashlib
import json
import shutil
import time
import urllib.request
from pathlib import Path

URL='https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_m.onnx'
SIZE=101259744
CHUNK=1024*1024


def validate_range(status, header, start, end):
    if status!=206 or header!=f'bytes {start}-{end}/{SIZE}':
        raise ValueError(f'Unexpected range response: {status} {header}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--proxy',default='http://127.0.0.1:7890')
    parser.add_argument('--workers',type=int,default=24)
    args=parser.parse_args()
    if not 1<=args.workers<=32:raise ValueError('Workers must be 1..32')
    if args.output.exists():raise ValueError('Output already exists')
    parts=args.output.with_suffix('.parts');parts.mkdir(exist_ok=True)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({'https':args.proxy}))
    with opener.open(urllib.request.Request(URL,method='HEAD'),timeout=30) as response:
        resolved=response.geturl()
    def fetch(index):
        start=index*CHUNK;end=min(SIZE,start+CHUNK)-1
        path=parts/f'{index:04d}.part';meta=parts/f'{index:04d}.json'
        if path.exists() and meta.exists():
            data=path.read_bytes();record=json.loads(meta.read_text())
            if (len(data)==end-start+1 and record.get('start')==start and record.get('end')==end
                    and record.get('sha256')==hashlib.sha256(data).hexdigest()):return index
        local=urllib.request.build_opener(urllib.request.ProxyHandler({'https':args.proxy}))
        with local.open(urllib.request.Request(resolved,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'}),timeout=40) as response:
            validate_range(response.status,response.headers.get('Content-Range'),start,end)
            data=response.read(end-start+2)
        if len(data)!=end-start+1:raise ValueError('Wrong chunk length')
        path.write_bytes(data)
        meta.write_text(json.dumps({'start':start,'end':end,'sha256':hashlib.sha256(data).hexdigest()}),encoding='utf-8')
        return index
    count=(SIZE+CHUNK-1)//CHUNK;failed=[];started=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(fetch,index):index for index in range(count)}
        done=0
        for future in concurrent.futures.as_completed(futures):
            try:future.result();done+=1
            except Exception as error:failed.append({'part':futures[future],'error':str(error)})
            if (done+len(failed))%8==0:print(f'{done}/{count} verified; {len(failed)} failed; {time.monotonic()-started:.1f}s',flush=True)
    if failed:
        print(json.dumps(failed),flush=True)
        raise RuntimeError('Incomplete download; verified parts retained for next invocation')
    combined=args.output.with_suffix('.assembled.partial')
    with combined.open('wb') as output:
        for index in range(count):
            with (parts/f'{index:04d}.part').open('rb') as source:shutil.copyfileobj(source,output)
    if combined.stat().st_size!=SIZE:raise ValueError('Wrong final size')
    import onnxruntime as ort
    session=ort.InferenceSession(str(combined),providers=['CPUExecutionProvider'])
    if session.get_inputs()[0].shape!=[1,3,640,640]:raise ValueError('Unexpected model input')
    digest=hashlib.sha256(combined.read_bytes()).hexdigest()
    combined.rename(args.output)
    args.output.with_suffix('.source.json').write_text(json.dumps({'url':URL,'bytes':SIZE,'sha256':digest,
        'upstreamDigest':None,'validation':'Range/length checked; ONNX Runtime loaded. SHA256 locally computed, not publisher-signed.',
        'input':session.get_inputs()[0].shape,'outputs':[o.shape for o in session.get_outputs()]},indent=2),encoding='utf-8')
    print(json.dumps({'complete':True,'sha256':digest,'seconds':time.monotonic()-started}),flush=True)


if __name__=='__main__':main()
