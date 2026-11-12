"""Compare measured reports without attributing differences to cooling hardware."""
import argparse
import json
from pathlib import Path


def metrics(report):
    video=report['video'];health=report['health'];phone=report['phone']
    pts=video.get('pts',{})
    span=(pts['last']-pts['first']) if pts.get('last') is not None and pts.get('first') is not None else None
    decoded=video.get('status')=='decoded'
    return dict(sessionSeconds=report['durationSeconds'],videoSpanSeconds=span,
        initialBatteryC=health.get('initialBatteryTemperatureC'),
        batteryPeakC=(health.get('batteryTemperatureC') or {}).get('max'),
        analysisMedianMs=(phone.get('pipelineMs') or {}).get('median'),
        analysisIntervalMs=phone.get('configuredIntervalMs'),
        videoGapsPerMinute=len(pts['gaps'])/(span/60) if decoded and span and span>0 else None,
        maxVideoGapSeconds=(pts.get('intervalSeconds') or {}).get('max') if decoded else None,
        stopSaveMs=report['stop'].get('totalMs'))


def compare(a,b):
    if a.get('schemaVersion')!=1 or b.get('schemaVersion')!=1:
        raise ValueError('Unsupported recording quality schema')
    first,second=metrics(a),metrics(b);notes=[]
    for key in ['sessionSeconds','analysisIntervalMs','initialBatteryC']:
        if first[key] is None or second[key] is None:notes.append(key+': unknown')
        elif first[key]!=second[key]:notes.append(key+': differs')
    for key in ['chargingStates','thermalStates']:
        x=set(a['health'].get(key,{}));y=set(b['health'].get(key,{}))
        if not x or not y:notes.append(key+': unknown')
        elif x!=y:notes.append(key+': observed states differ')
    if a['video'].get('status')!='decoded' or b['video'].get('status')!='decoded':
        notes.append('Video comparison incomplete: full decoding required')
    for key in ['width','height','averageRate']:
        x=a['video'].get('containerMetadata',{}).get(key);y=b['video'].get('containerMetadata',{}).get(key)
        if x is None or y is None:notes.append('video.'+key+': unknown')
        elif x!=y:notes.append('video.'+key+': differs')
    for key in ['af_mode','focus_distance','requested_af_mode','requested_focus_distance','ae_mode','actualEv']:
        x=a.get('cameraSettings',{}).get('fields',{}).get(key,{})
        y=b.get('cameraSettings',{}).get('fields',{}).get(key,{})
        if not x.get('values') or not y.get('values') or x.get('missing') or y.get('missing'):
            notes.append('camera.'+key+': unknown or incomplete')
        elif x['values']!=y['values']:notes.append('camera.'+key+': differs')
    notes.append('Ambient conditions, cooling installation, initial chip temperature, camera settings and driving scenes are not controlled by these reports')
    rows=[dict(metric=k,before=v,after=second[k],difference=second[k]-v if v is not None and second[k] is not None else None)for k,v in first.items()]
    return dict(schemaVersion=1,before=a['sessionId'],after=b['sessionId'],rows=rows,conditions=notes,
                conclusion='Descriptive comparison only; no cooling benefit or reliability verdict',
                sources=[a.get('sources',[]),b.get('sources',[])])


LABELS={'sessionSeconds':'会话范围（秒）','videoSpanSeconds':'视频PTS跨度（秒）','initialBatteryC':'首条电池温度（°C）',
 'batteryPeakC':'最高电池温度（°C）','analysisMedianMs':'分析耗时中位（ms）',
 'analysisIntervalMs':'配置分析间隔（ms）','videoGapsPerMinute':'每分钟视频间隔>200ms（次）',
 'maxVideoGapSeconds':'最大视频间隔（秒）','stopSaveMs':'STOP请求至保存（ms）'}


def markdown(result):
    def value(v):return '未知' if v is None else str(round(v,3))
    lines=['# 录像质量对照','',f"A：{result['before']}；B：{result['after']}",'',
        '| 指标 | A | B | B−A |','|---|---:|---:|---:|']
    lines += [f"| {LABELS[r['metric']]} | {value(r['before'])} | {value(r['after'])} | {value(r['difference'])} |"for r in result['rows']]
    lines += ['', '差值只描述这两份报告，不自动判断改善。电池温度不是芯片温度；分析间隔越长会减少观测次数，也增加等待。', '',
        '比较条件（unknown表示缺项，differs表示不同）：','']
    lines += ['- '+n for n in result['conditions']]
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path);parser.add_argument('after',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.output.resolve() in (args.before.resolve(),args.after.resolve()) or args.output.with_suffix('.md').resolve() in (args.before.resolve(),args.after.resolve()):
        parser.error('Output must not overwrite either input')
    result=compare(*[json.loads(p.read_text(encoding='utf-8-sig'))for p in [args.before,args.after]])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    args.output.with_suffix('.md').write_text(markdown(result),encoding='utf-8')
