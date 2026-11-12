import pathlib,time,json,subprocess,sys,shutil
p=pathlib.Path(__file__).resolve().parent
project=p.parents[1]
raw=project.parent/'20261103_073507'
def status(stage,**extra):
    (p/'import-status.json').write_text(json.dumps(dict(stage=stage,**extra),indent=2),encoding='utf-8')
deadline=time.monotonic()+2400
while time.monotonic()<deadline:
    size=(raw/'camera.mp4').stat().st_size if (raw/'camera.mp4').exists() else 0
    status('transferring',bytes=size,expectedBytes=1511933021)
    if size==1511933021: break
    time.sleep(15)
else:
    status('incomplete',reason='Transfer did not reach expected size within 40 minutes')
    sys.exit(1)
time.sleep(3)
status('auditing')
r=subprocess.run([sys.executable,str(project/'tools/replay/recording_quality.py'),str(raw),'--decode','--output',str(p/'quality.json')],capture_output=True,text=True,encoding='utf-8',errors='replace')
(p/'audit.log').write_text(r.stdout+'\n'+r.stderr,encoding='utf-8')
if r.returncode:
    status('audit_failed');sys.exit(r.returncode)
cache=project.parent/'.adas-analysis/quality';cache.mkdir(parents=True,exist_ok=True)
shutil.copy2(p/'quality.json',cache/'20261103_073507.json')
status('complete',report=str(p/'quality.md'))
