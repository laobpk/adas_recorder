"""Bounded live cooling trial; normal UI STOP, then pull and audit this session only."""
import datetime, json, pathlib, re, subprocess, sys, time, xml.etree.ElementTree as ET
OUT = pathlib.Path(__file__).resolve().parent
ROOT = OUT.parents[2]
SERIAL = '192.168.10.101:43025'
SID = '20261102_202258'
REMOTE = '/sdcard/Android/data/com.example.adasrecorder/files/ADAS/' + SID
DEADLINE = datetime.datetime.fromisoformat('2026-11-02T20:52:58+08:00').timestamp()

def adb(*args, timeout=25):
    p = subprocess.run(['adb', '-s', SERIAL, *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    if p.returncode: raise RuntimeError(p.stderr or p.stdout)
    return p.stdout

def state():
    root = ET.fromstring(adb('shell','run-as','com.example.adasrecorder','cat','shared_prefs/recording_status.xml'))
    return {n.attrib['name']: n.text for n in root}

def status(**kw):
    kw['updatedAt'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (OUT/'status.json').write_text(json.dumps(kw, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(kw, ensure_ascii=False), flush=True)

def stop():
    s = state()
    if s.get('session') != SID: raise RuntimeError('Session changed; will not stop another session')
    if s.get('state') == 'IDLE': return
    adb('shell','input','keyevent','224')
    adb('shell','am','start','-n','com.example.adasrecorder/.MainActivity')
    for attempt in range(3):
        adb('shell','uiautomator','dump','/sdcard/adas-cooling-stop.xml')
        ui = ET.fromstring(adb('shell','cat','/sdcard/adas-cooling-stop.xml'))
        node = next((n for n in ui.iter('node') if n.get('text') == 'STOP' and n.get('enabled') == 'true'), None)
        if node is not None:
            x1,y1,x2,y2 = map(int,re.findall(r'\d+',node.get('bounds')))
            adb('shell','input','tap',str((x1+x2)//2),str((y1+y2)//2))
            break
        time.sleep(2)
    else: raise RuntimeError('STOP not visible; manual stop required')
    for _ in range(60):
        s = state()
        if s.get('state') == 'IDLE': return
        if s.get('state') == 'ERROR': raise RuntimeError(str(s))
        time.sleep(2)
    raise RuntimeError('STOP saving exceeded 120 seconds; not force killing recorder')

def main():
    status(stage='monitoring', session=SID, plannedStop='2026-11-02T20:52:58+08:00')
    failures = 0
    while time.time() < DEADLINE:
        try:
            s = state()
            battery = adb('shell','dumpsys','battery').split('[EventLogBuffer]')[0]
            thermal = adb('shell','dumpsys','thermalservice')
            sample = dict(time=datetime.datetime.now(datetime.timezone.utc).isoformat(), state=s, battery=battery, thermal=thermal,
                          latestAnalysis=adb('shell','tail','-n','1',REMOTE+'/perception.jsonl'))
            with (OUT/'samples.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(sample,ensure_ascii=False)+'\n')
            temp = re.search(r'^\s*temperature:\s*(\d+)',battery,re.M)
            level = re.search(r'^\s*level:\s*(\d+)',battery,re.M)
            t = int(temp[1])/10 if temp else None
            status(stage='monitoring', session=SID, batteryC=t, batteryPct=int(level[1]) if level else None, recordingState=s.get('state'), secondsRemaining=max(0,round(DEADLINE-time.time())))
            failures = 0
            if s.get('session') != SID or s.get('state') != 'RECORDING': break
            if (t is not None and t >= 46) or (level and int(level[1]) <= 20):
                status(stage='early_stop_threshold',batteryC=t)
                break
        except Exception as e:
            failures += 1
            status(stage='monitor_error',error=str(e),failures=failures)
            if failures >= 3: break
        time.sleep(min(30,max(0,DEADLINE-time.time())))
    status(stage='stopping',session=SID)
    stop()
    status(stage='pulling',session=SID)
    adb('pull',REMOTE,str(ROOT/SID),timeout=600)
    status(stage='auditing',session=SID)
    audit = OUT.parents[1]/'tools'/'replay'/'recording_quality.py'
    p = subprocess.run([sys.executable,str(audit),str(ROOT/SID),'--decode','--output',str(OUT/'quality.json')],capture_output=True,text=True,encoding='utf-8',errors='replace')
    (OUT/'audit.log').write_text(p.stdout+'\n'+p.stderr,encoding='utf-8')
    if p.returncode: raise RuntimeError('Audit failed; see audit.log')
    status(stage='complete',session=SID,report=str(OUT/'quality.json'))

if __name__ == '__main__':
    try: main()
    except Exception as e:
        status(stage='needs_attention',error=str(e),session=SID)
        raise
