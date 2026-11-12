"""Re-run frozen development scenes; equality is not an accuracy metric."""
import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
import perception

PROJECT = Path(__file__).resolve().parents[2]


def compare(baseline, result):
    old = baseline['frames']
    new = result['frames']
    aligned = len(old) == len(new) and all(abs(a['time']-b['time']) < 1e-6 for a,b in zip(old,new))
    changed = sum(any(a[k] != b[k] for k in ('objects','lanes','lanePixelFraction')) for a,b in zip(old,new)) if aligned else None
    items = [i for f in new for i in f.get('attentionEvidence',{}).get('items',[])]
    evidence_valid = all(f.get('attentionEvidence',{}).get('sourceTime') == f['time'] for f in new)
    return dict(aligned=aligned,changedCoreFrames=changed,passed=aligned and changed == 0 and evidence_valid,
                frames=len(new),objects=sum(len(f['objects']) for f in new),
                laneCandidateFrames=sum(bool(f['lanes']) for f in new),
                roadFrames=sum('roadContext' in f for f in new),sameTimeEvidence=evidence_valid,
                roadSupport=dict(Counter(i['roadSupport'] for i in items)),
                evidenceItems=len(items),accuracy='not_measured_no_ground_truth')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(Path(__file__).with_name('regression_cases.json').read_text(encoding='utf-8'))
    rows=[]
    for case in manifest['cases']:
        row=dict(name=case['name'],role=case['role'],passed=False)
        try:
            path=PROJECT/case['baseline']
            if hashlib.sha256(path.read_bytes()).hexdigest()!=case['baselineSha256']:
                raise ValueError('Frozen baseline changed')
            baseline=json.loads(path.read_text(encoding='utf-8'))
            if len(baseline['frames'])!=case['expectedFrames']:
                raise ValueError('Baseline frame count differs from manifest')
            if perception.signature(PROJECT.parent/case['session'])!=baseline['sourceSignature']:
                raise ValueError('Source signature changed')
            job=perception.start(PROJECT.parent,case['session'],dict(case['params'],pipeline='combined'))
            while job['id'] in perception.ACTIVE:
                time.sleep(.2)
            if job['status']!='complete':
                raise ValueError(job.get('error',job['status']))
            result=perception.read_result(PROJECT.parent,case['session'],job['id'])
            row.update(compare(baseline,result),runId=job['id'],timing=job['timing'],elapsedSeconds=job['elapsedSeconds'],modelSha256=job['modelSha256'])
        except Exception as error:
            row['error']=str(error)
        rows.append(row)
        print(json.dumps(row,ensure_ascii=False),flush=True)
        (args.out/'results.json').write_text(json.dumps(dict(cases=rows,gaps=manifest['gaps']),ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 固定场景回归','', '这些是开发回归样本，不是独立验收集。完全一致只证明行为保持，不代表识别准确。','', '| 场景 | 帧 | 目标观测 | 核心变化帧 | 道路覆盖帧 | 总秒数 | 通过 |','|---|---:|---:|---:|---:|---:|---|']
    for r in rows:
        lines.append('| '+' | '.join(str(r.get(k,'—')) for k in ('name','frames','objects','changedCoreFrames','roadFrames','elapsedSeconds','passed'))+' |')
    lines+=['','限速/交通灯未在本任务运行；道路支持未知不等于漏检。目标观测数是各帧框数之和，不是车辆数量。耗时不含最终JSON写入。','', '待补覆盖：'+ '、'.join(manifest['gaps'])]
    (args.out/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return 0 if all(r['passed'] for r in rows) else 1


if __name__=='__main__':
    raise SystemExit(main())
