const $ = id => document.getElementById(id);
const video = $('video');
let sessions = [], data = null, time = 0, token = 0, routePoints = [], routeProject = null;
const colors = ['#137958', '#b95145', '#7964ac'];
const fmt = t => `${String(Math.floor(Math.max(0,t)/60)).padStart(2,'0')}:${(Math.max(0,t)%60).toFixed(1).padStart(4,'0')}`;
const fixed = (n, unit, digits=1) => n == null ? '—' : `${n.toFixed(digits)} ${unit}`;
function previous(points, t) {
  let lo=0, hi=points.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(points[mid][0]<=t)lo=mid+1;else hi=mid;}
  return lo ? points[lo-1] : null;
}
function canvas(id){
  const c=$(id), r=c.getBoundingClientRect(), d=devicePixelRatio||1;
  c.width=Math.round(r.width*d);c.height=Math.round(r.height*d);
  const ctx=c.getContext('2d');ctx.scale(d,d);return {c,ctx,w:r.width,h:r.height};
}
function chart(id,points,axes,gap){
  const {ctx,w,h}=canvas(id), left=46, right=w-10, top=12, bottom=h-22;
  let min=Infinity,max=-Infinity;
  for(const p of points)for(const a of axes)if(p[a]!=null){min=Math.min(min,p[a]);max=Math.max(max,p[a]);}
  if(!Number.isFinite(min)){ctx.fillStyle='#68746e';ctx.fillText('无数据',left,h/2);return;}
  if(max===min){min-=1;max+=1;}
  const margin=(max-min)*.08; min-=margin;max+=margin;
  const x=t=>left+t/data.duration*(right-left),y=v=>bottom-(v-min)/(max-min)*(bottom-top);
  ctx.font='11px Segoe UI';ctx.lineWidth=1;
  for(let n=0;n<3;n++){const value=min+(max-min)*n/2;ctx.strokeStyle='#edf0ee';ctx.beginPath();ctx.moveTo(left,y(value));ctx.lineTo(right,y(value));ctx.stroke();ctx.fillStyle='#68746e';ctx.fillText(value.toFixed(1),3,y(value)+4);}
  for(const g of data.gaps.filter(g=>g.type==='相机回调间隔')){ctx.fillStyle='#b9514517';ctx.fillRect(x(g.start),top,Math.max(2,x(g.end)-x(g.start)),bottom-top);}
  axes.forEach((a,i)=>{ctx.strokeStyle=colors[i];ctx.beginPath();let last=null;for(const p of points){if(p[a]==null){last=null;continue;}if(last&&p[0]-last[0]<=gap)ctx.lineTo(x(p[0]),y(p[a]));else ctx.moveTo(x(p[0]),y(p[a]));last=p;}ctx.stroke();});
  ctx.strokeStyle='#252b29';ctx.beginPath();ctx.moveTo(x(time),top);ctx.lineTo(x(time),bottom);ctx.stroke();ctx.fillStyle='#68746e';ctx.fillText('00:00',left,h-5);ctx.fillText(fmt(data.duration),Math.max(left,right-54),h-5);
}
function drawRoute(){
  const {ctx,w,h}=canvas('route');routePoints=data.gps.filter(p=>p[1]!=null&&p[2]!=null);routeProject=null;
  if(!routePoints.length){ctx.fillStyle='#68746e';ctx.fillText('无定位数据',20,35);return;}
  const base=routePoints[0], cos=Math.cos(base[1]*Math.PI/180);
  const coords=routePoints.map(p=>[(p[2]-base[2])*111320*cos,(p[1]-base[1])*111320]);
  let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
  for(const [x,y] of coords){minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y);}
  const scale=Math.min((w-40)/Math.max(10,maxX-minX),(h-40)/Math.max(10,maxY-minY));
  routeProject=p=>[w/2+((p[2]-base[2])*111320*cos-(minX+maxX)/2)*scale,h/2-((p[1]-base[1])*111320-(minY+maxY)/2)*scale];
  ctx.strokeStyle='#158060';ctx.lineWidth=2;ctx.beginPath();let last=null;
  for(const p of routePoints){const [x,y]=routeProject(p);if(last&&p[0]-last[0]<=3)ctx.lineTo(x,y);else ctx.moveTo(x,y);last=p;}ctx.stroke();
  const p=previous(routePoints,time);if(p){const [x,y]=routeProject(p);ctx.fillStyle=time-p[0]>3?'#9b5149':'#252b29';ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();}
  ctx.fillStyle='#68746e';ctx.font='11px Segoe UI';ctx.fillText(`横向 ${Math.round(maxX-minX)} m · 纵向 ${Math.round(maxY-minY)} m`,12,h-8);
}
function render(){
  if(!data)return;
  $('elapsed').textContent=fmt(time);$('seek').value=time;
  $('wall').textContent=new Date(data.wallStartMs+time*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false});
  const gps=previous(data.gps,time), health=previous(data.health,time), fresh=gps&&time-gps[0]<=3, warm=health&&time-health[0]<=3;
  $('speed').textContent=fixed(fresh&&gps[3]!=null?gps[3]*3.6:null,'km/h');
  $('accuracy').textContent=fixed(fresh?gps[4]:null,'m');
  $('temp').textContent=fixed(warm?health[1]:null,'°C');$('battery').textContent=fixed(warm?health[2]:null,'%',0);
  $('screen').textContent=warm?(health[4]==='true'?'亮屏':health[4]==='false'?'息屏':'未记录'):'—';
  $('gps-state').textContent=fresh?`定位有效 · ${gps[1]?.toFixed(5)}, ${gps[2]?.toFixed(5)}`:gps?`定位已 ${fixed(time-gps[0],'秒')} 未更新`:'尚无定位';
  chart('speed-chart',data.gps.map(p=>[p[0],p[3]==null?null:p[3]*3.6]),[1],3);
  chart('temp-chart',data.health,[1],3);
  chart('imu-chart',data.imu[$('imu-mode').value],[1,2,3],Infinity);
  drawRoute();
}
function seek(t){if(!data)return;time=Math.max(0,Math.min(data.duration,t));if(data.hasVideo&&Number.isFinite(video.duration))video.currentTime=Math.min(time,video.duration);render();}
function fillSelect(id,items,label){const el=$(id);el.replaceChildren(new Option(label,''));for(const [value,name] of items)el.add(new Option(name,value));}
function filterSessions(){
  const vehicle=$('vehicle').value,mount=$('mount').value;
  $('sessions').replaceChildren();
  for(const s of sessions){if(vehicle&&(s.profile?.vehicleId||'unknown')!==vehicle)continue;if(mount&&(s.profile?.mountId||'unknown')!==mount)continue;
    const b=document.createElement('button');b.className='session'+(data?.id===s.id?' active':'');b.textContent=s.id;
    const small=document.createElement('small');small.textContent=s.profile?.vehicleName||'未记录车辆';b.append(small);b.onclick=()=>selectSession(s.id);$('sessions').append(b);
  }
  if(!$('sessions').children.length)$('sessions').textContent='无匹配会话';
}
// Phone logs currently contain counts/timing, not saved bounding boxes or lane masks.
const phonePanel=document.createElement('section');phonePanel.className='gaps';
phonePanel.innerHTML='<h2>手机分析质量</h2><p id="phone-quality-summary"></p><p id="phone-quality-current"></p><div id="phone-quality-gaps"></div><small>仅表示分析日志连续性，不代表识别准确率。新日志可查看源帧车辆框；旧日志无坐标时仅显示数量。车道坐标尚未保存。</small>';
document.querySelector('.gaps').after(phonePanel);
const qualityPanel=document.createElement('section');qualityPanel.className='gaps';qualityPanel.id='recording-quality';
phonePanel.before(qualityPanel);
let qualityRequest=0;
window.addEventListener('session-loading',()=>{qualityRequest++;qualityPanel.replaceChildren();});
window.addEventListener('session-selected',async e=>{
 const request=++qualityRequest,id=e.detail.id;
 qualityPanel.textContent='读取录像质量报告…';
 try{
  const response=await fetch(`/api/recording-quality/${encodeURIComponent(id)}`);
  if(!response.ok)throw Error(`请求失败 (${response.status})`);
  const value=await response.json();if(request!==qualityRequest)return;
  qualityPanel.replaceChildren();const heading=document.createElement('h2');heading.textContent='录像质量报告';qualityPanel.append(heading);
  const note=document.createElement('p');qualityPanel.append(note);
  if(value.status!=='ready'){note.textContent=value.status==='stale'?'源文件已变化，旧质量报告已隐藏，需要重新生成。':value.status==='not_generated'?'尚未生成完整质量报告；没有报告不代表录像无问题。':'质量报告无效，需要重新生成。';return;}
  const r=value.report, v=r.video, temp=r.health.batteryTemperatureC;
  note.textContent=`电池最高 ${temp?temp.max.toFixed(1):'未知'} °C · 实际MP4 ${v.status==='decoded'?`${v.frames} 帧，${v.pts.gaps.length} 处 >200ms间隔`:v.status==='decode_error'?'解码失败，结果不完整':'未完整检查'} · 相机回调 ${r.cameraCallbacks.gaps.length} 处 >200ms间隔 · STOP至保存 ${r.stop.totalMs==null?'未知':r.stop.totalMs.toFixed(0)+' ms'}`;
  const detail=document.createElement('details'),summary=document.createElement('summary');summary.textContent='查看每5分钟趋势';detail.append(summary);
  for(const b of r.bins){const line=document.createElement('p');line.textContent=`${fmt(b.start)}–${fmt(b.end)} · 电池最高 ${b.temperatureC?.max.toFixed(1)??'未知'} °C · 推理中位 ${b.pipelineMs?.median.toFixed(0)??'未知'} ms`;detail.append(line);}qualityPanel.append(detail);
  const download=document.createElement('a');download.textContent='下载完整质量JSON';download.href=`/api/recording-quality/${encodeURIComponent(id)}`;download.download=`${id}-quality.json`;qualityPanel.append(download);
  const caution=document.createElement('p');caution.textContent='解码成功不等于连续性通过。电池温度不是芯片温度，不能单独证明热导致卡顿。报告生成时记录完整哈希；页面仅以文件大小和修改时间检查是否变化。';qualityPanel.append(caution);
 }catch(error){if(request===qualityRequest)qualityPanel.textContent=`质量报告读取失败：${error.message}`;}
});
const phoneInspect=document.createElement('button');phoneInspect.id='phone-inspect';phoneInspect.textContent='查看此时已完成分析的源帧与车辆框';phoneInspect.disabled=true;phonePanel.append(phoneInspect);
const phoneSnapshot=document.createElement('canvas');phoneSnapshot.id='phone-source-frame';phoneSnapshot.hidden=true;phoneSnapshot.style.cssText='max-width:100%;height:auto;display:none';phonePanel.append(phoneSnapshot);
const phoneSnapshotNote=document.createElement('p');phoneSnapshotNote.id='phone-source-note';phonePanel.append(phoneSnapshotNote);
const phoneSourceVideo=document.createElement('video');phoneSourceVideo.muted=true;phoneSourceVideo.preload='metadata';
let phoneInspectionToken=0;
function clearPhoneSnapshot(){phoneInspectionToken++;phoneSourceVideo.onseeked=null;phoneSourceVideo.onloadeddata=null;phoneSourceVideo.onerror=null;phoneSourceVideo.removeAttribute('src');phoneSourceVideo.load();phoneSnapshot.hidden=true;phoneSnapshot.style.display='none';phoneSnapshotNote.textContent='';}
function currentPhoneRecord(){const frames=data?.phoneQuality?.frames||[],t=video.currentTime||0;let lo=0,hi=frames.length;while(lo<hi){const mid=(lo+hi)>>1;if(frames[mid].completed<=t)lo=mid+1;else hi=mid;}const f=frames[lo-1];return f&&t-f.received<2.5?f:null;}
phoneInspect.onclick=()=>{
 clearPhoneSnapshot();const f=currentPhoneRecord();if(!f?.boxes||!data?.hasVideo)return;
 const request=phoneInspectionToken,sessionId=data.id;
 phoneSnapshotNote.textContent='定位源帧中…';
 const draw=()=>{if(request!==phoneInspectionToken||data?.id!==sessionId)return;
 const [w,h]=f.imageSize;
 if(!phoneSourceVideo.videoWidth||Math.abs(phoneSourceVideo.videoWidth/phoneSourceVideo.videoHeight-w/h)>.005){phoneSnapshotNote.textContent='录像与分析画面比例不匹配，已隐藏车辆框';return;}
 phoneSnapshot.width=w;phoneSnapshot.height=h;const ctx=phoneSnapshot.getContext('2d');ctx.drawImage(phoneSourceVideo,0,0,w,h);ctx.strokeStyle='#ffdb00';ctx.lineWidth=2;ctx.font='14px sans-serif';ctx.fillStyle='#ffdb00';
 for(const [x1,y1,x2,y2,score] of f.boxes){ctx.strokeRect(x1,y1,x2-x1,y2-y1);ctx.fillText('机动车 '+(score*100).toFixed(0)+'%',Math.min(x1,Math.max(0,w-100)),Math.min(h-3,y2+16));}
 phoneSnapshot.hidden=false;phoneSnapshot.style.display='block';phoneSnapshotNote.textContent=`固定源帧检查 · ${sessionId} · ${fmt(f.source)} · ${f.boxes.length} 个车辆候选。按源时间定位录像邻近帧，跨丢帧处可能不完全重合；非当前播放画面的框。`;
 };
 phoneSourceVideo.onerror=()=>{if(request===phoneInspectionToken)phoneSnapshotNote.textContent='无法读取源视频';};
 phoneSourceVideo.onloadeddata=()=>{if(request!==phoneInspectionToken)return;phoneSourceVideo.onloadeddata=null;if(f.source<0||f.source>phoneSourceVideo.duration){phoneSnapshotNote.textContent='源时间超出录像范围';return;}phoneSourceVideo.onseeked=draw;if(Math.abs(phoneSourceVideo.currentTime-f.source)<.001)draw();else phoneSourceVideo.currentTime=f.source;};
 phoneSourceVideo.src=`/video/${encodeURIComponent(sessionId)}`;phoneSourceVideo.load();
};
function renderPhoneQuality(session){
  const q=session?.phoneQuality, target=$('phone-quality-summary'), list=$('phone-quality-gaps');list.replaceChildren();
  if(!q?.present){target.textContent='没有手机分析日志：可能未开启、未导入或启动失败，不能据此判定没有障碍物。';return;}
  target.textContent=`${q.frames.length} 次有效分析 · 错误 ${q.errors} · 无效行 ${q.invalid} · 坐标异常 ${q.invalidBoxes||0} · 链路中位 ${q.pipelineMedianMs?.toFixed(0)??'—'} ms · 最大完成间隔 ${q.maxCompletionGapSeconds?.toFixed(2)??'—'} s · 配置分析间隔 ${q.configuredIntervalMs==null?'未知':q.configuredIntervalMs/1000+' s'}${q.invalidConfiguration?'（配置文件无效）':''}。2.5秒为观察过期界限，低频配置产生的等待也会列出。`;
  for(const g of q.gaps){const b=document.createElement('button');b.className='gap';b.textContent=`超过2.5秒无新完成结果：${fmt(g.start)} → ${fmt(g.end)}`;b.onclick=()=>seek(g.start);list.append(b);}
  if(!q.gaps.length)list.textContent='未发现超过2.5秒的无新完成结果区间（含首尾）。';
}
function updatePhoneFrame(){
  const q=data?.phoneQuality, t=video.currentTime||0;phoneInspect.disabled=!data?.hasVideo||!currentPhoneRecord()?.boxes;
  const frames=q?.frames||[];let lo=0,hi=frames.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(frames[mid].completed<=t)lo=mid+1;else hi=mid;}
  const f=frames[lo-1];
  $('phone-quality-current').textContent=!q?.present?'':!f?'此时尚无已完成分析':t-f.received>=2.5?'此时最近观察帧已过期':`此时已完成的观察：车辆候选 ${f.vehicles} · 源帧 ${fmt(f.source)} · 接收后 ${(t-f.received).toFixed(2)} s`;
}
video.addEventListener('timeupdate',updatePhoneFrame);
window.addEventListener('session-loading',()=>{clearPhoneSnapshot();phoneInspect.disabled=true;renderPhoneQuality(null);$('phone-quality-current').textContent='';});
window.addEventListener('session-selected',e=>{renderPhoneQuality(e.detail);updatePhoneFrame();});
async function selectSession(id){
  if((window.installationDirty || window.reviewDirty) && !confirm('当前安装档案或复核编辑尚未保存，是否放弃修改并切换会话？'))return;
  window.installationDirty=false;
  window.dispatchEvent(new Event('session-loading'));
  const current=++token;video.pause();data=null;video.removeAttribute('src');video.load();$('status').textContent='读取数据…';
  try{
    const response=await fetch(`/api/sessions/${encodeURIComponent(id)}`);if(!response.ok)throw Error(`读取失败 (${response.status})`);
    const result=await response.json();if(current!==token)return;data=result;time=0;
    $('title').textContent=id;$('profile').textContent=`${data.profile?.vehicleName||'未记录车辆'} · ${data.profile?.mountLabel||'未记录安装位置'} · ${data.profile?.calibrationStatus==='calibrated'?'已标定':'未标定'}`;
    $('status').textContent='';$('seek').max=data.duration;$('total').textContent=fmt(data.duration);
    video.hidden=!data.hasVideo;$('no-video').hidden=data.hasVideo;
    if(data.hasVideo){video.src=`/video/${encodeURIComponent(id)}`;video.playbackRate=Number($('rate').value);}
    $('summary').textContent=`${data.frames.toLocaleString()} 次相机回调 · ${data.gps.length.toLocaleString()} GPS 点 · ${data.gaps.length} 处采样间隔（实际MP4连续性需解码检查）`;
    $('gap-list').replaceChildren();
    for(const g of data.gaps){const b=document.createElement('button');b.className='gap';const name=document.createElement('span'),range=document.createElement('span');name.textContent=g.type;range.textContent=`${fmt(g.start)} → ${fmt(g.end)} · ${g.seconds.toFixed(3)} s`;b.append(name,range);b.onclick=()=>seek(g.start);$('gap-list').append(b);}
    if(!data.gaps.length)$('gap-list').textContent='未检测到超过阈值的采样间隔';
    filterSessions();render();window.dispatchEvent(new CustomEvent('session-selected',{detail:data}));
  }catch(error){if(current===token)$('status').textContent=error.message;}
}
$('vehicle').onchange=()=>{const vehicle=$('vehicle').value;fillSelect('mount',new Map(sessions.filter(s=>!vehicle||(s.profile?.vehicleId||'unknown')===vehicle).map(s=>[s.profile?.mountId||'unknown',s.profile?.mountLabel||'未记录安装位置'])),'全部安装位置');filterSessions();};
$('mount').onchange=filterSessions;$('rate').onchange=()=>{video.playbackRate=Number($('rate').value);};
$('seek').oninput=e=>seek(Number(e.target.value));$('imu-mode').onchange=render;
video.ontimeupdate=()=>{if(data){time=video.currentTime;render();}};
video.onerror=()=>{if(data?.hasVideo)$('status').textContent='视频无法播放，请检查文件完整性或浏览器解码支持';};
video.onloadedmetadata=()=>{video.playbackRate=Number($('rate').value);};
for(const id of ['speed-chart','temp-chart','imu-chart'])$(id).onclick=e=>{if(!data)return;const r=$(id).getBoundingClientRect();seek((e.clientX-r.left-46)/(r.width-56)*data.duration);};
$('route').onclick=e=>{if(!routeProject)return;const r=$('route').getBoundingClientRect();let best=null,dist=Infinity;for(const p of routePoints){const [x,y]=routeProject(p),d=(x-e.clientX+r.left)**2+(y-e.clientY+r.top)**2;if(d<dist){best=p;dist=d;}}if(best)seek(best[0]);};
window.addEventListener('resize',render);

window.addEventListener('DOMContentLoaded',()=>{
  const panel=document.createElement('section');panel.className='installation';panel.id='demo-panel';
  panel.innerHTML='<h2>一键示例 <small>已有录像 · 离线证据</small></h2><div class="perception-bar" id="demo-buttons"></div><p id="demo-status" role="status">选择示例会切换会话和分析结果，定位后保持暂停。</p>';
  document.querySelector('.primary').before(panel);
  const demos=[
    {id:'lane-continuous-450',label:'路口连续 · 30秒',session:'20261031_175639',time:450.02543333333335,run:'9dfaf830-9e99-518b-8385-df1c1cafdb5d',note:'5 fps离线预测，30秒连续片段；可播放查看车辆、道路和标线变化。相邻重叠仅衡量画面变化，不确认本车道或驾驶风险。'},
    {id:'lane-continuous-690',label:'高架连续 · 30秒',session:'20261031_175639',time:690.0406777777778,run:'40a2685d-a27a-5db5-af71-9b9e307d37ab',note:'5 fps离线预测，30秒连续片段；可播放查看车辆、道路和标线变化。相邻重叠仅衡量画面变化，不确认本车道或驾驶风险。'},
    {id:'lane-new-commute',label:'新通勤 · 车辆与道路',session:'20261031_175639',time:450.025,run:'f5b228fd-de3a-5537-85d5-86b7e17310f5',note:'每30秒抽样，共56帧；只在样本附近显示。可开启道路区域和边界形状对照；黄/紫只是形状，不确认车道、护栏或通行区域。'},
    {id:'signal-dedicated',label:'专用灯体 · 路口对照',session:'20261031_175639',time:480.025,run:'3d5c01b0-3453-590d-9ea9-405436f7d5a8',note:'07:20–08:10，每2秒抽样；只在样本附近显示。未分析不等于没有灯，非通行建议。两模型阈值不同，不作为严格准确率排名。'},
    {id:'signal-baseline',label:'通用灯候选 · 同段对照',session:'20261031_175639',time:480.025,run:'3115137f-b9ec-51fe-9f72-c22ba225e0a1',note:'07:20–08:10，每2秒抽样；只在样本附近显示。未分析不等于没有灯，非通行建议。两模型阈值不同，不作为严格准确率排名。'},
    {id:'attention-night',label:'夜间位置与道路 · 30秒',session:'20261020_202922',time:1800.1,run:'c27d1e69-7215-4d0d-956d-df344cf0b309',note:'30:00–30:30：勾选离线感知的“画面位置与道路证据（实验）”。未知不等于安全，位置颜色不是本车道。'},
    {id:'attention-occlusion',label:'货车遮挡 · 证据对照',session:'20261021_073437',time:2125.51,run:'10172077-ec18-4c73-aaea-1531bb6b4bda',note:'35:25.46–35:26.46：已有6个采样帧，勾选位置与道路证据。存在部分遮挡，不补预测框，也不认定连续漏检。'},
    {id:'attention',label:'画面位置与道路证据 · 实验',time:540.10,run:'b544315a-b026-4ef6-9bca-59dbc8e21e49',mode:'temporal',note:'在离线感知面板勾选“画面位置与道路证据（实验）”：橙=画面中央，蓝=其他；不是本车道或风险。开关默认关闭。'},
    {id:'combined',label:'综合场景 · 车辆＋车道＋双牌',time:540.10,run:'10a6d233-1476-44db-ae76-1f2ae279e8ad',mode:'temporal',note:'08:59–09:02：同一批原始帧的车辆、车道与双牌证据；点击播放，标牌缺失仍显示中断。'},
    {id:'vehicles',label:'车辆与车道 · 30秒',time:3000.025,run:'7f0e5c91-ec26-47f0-b761-a69cc69f5fd2',note:'50:00–50:30：YOLOP车辆组合与车道候选，点击视频播放查看。'},
    {id:'two-signs',label:'双牌80 / 40 · 单帧',time:540.10,mode:'merged',note:'09:00.1：同帧两块牌分别读取80和40；单帧证据，不代表本车道有效限速。'},
    {id:'dual-window',label:'双牌 · 连续片段',time:540.10,mode:'temporal',note:'09:00.1–09:02.0：双牌连续采样实验，含漏检与重置；点击播放，不补猜缺失数字。'},
    {id:'continuity',label:'60牌 · 连续与中断',time:2130.8,mode:'temporal',note:'35:30.8：60连续3帧；播放到35:31.1观察累计重置，随后证据过期。'}
  ];
  let requestId=0;
  const waitFor=(predicate,valid)=>new Promise((resolve,reject)=>{
    const started=Date.now();const poll=()=>{if(!valid())return reject(Error('cancelled'));if(predicate())return resolve();if(Date.now()-started>20000)return reject(Error('读取超时，请重试'));setTimeout(poll,50);};poll();
  });
  window.addEventListener('session-loading',()=>{requestId++;$('demo-status').textContent='正在切换会话';});
  for(const demo of demos){
    const button=document.createElement('button');button.type='button';button.id='demo-'+demo.id;button.textContent=demo.label;
    button.onclick=async()=>{
      let local=++requestId;
      const targetSession=demo.session||'20261022_073907';
      try{
        if(data?.id!==targetSession){
          // selectSession retains the existing unsaved-edit confirmation.
          const before=token;const pending=selectSession(targetSession);local=requestId;await pending;
          if(token===before)return;
        }
        if(local!==requestId||data?.id!==targetSession)return;
        const selectedToken=token,valid=()=>local===requestId&&selectedToken===token;
        $('demo-status').textContent='正在定位示例…';
        await waitFor(()=>video.readyState>=1,valid);
        $('sign-visible').checked=!!demo.mode;
        if(demo.mode)$('sign-mode').value=demo.mode;
        $('sign-mode').dispatchEvent(new Event('change'));$('sign-visible').dispatchEvent(new Event('change'));
        if(demo.run){
          await waitFor(()=>Array.from($('pred-history').options).some(o=>o.value===demo.run),valid);
          window.dispatchEvent(new CustomEvent('review-jump',{detail:{sessionId:data.id,runId:demo.run,time:demo.time,predictionView:'refined',showCandidates:true,requestCurrent:valid}}));
        }else{seek(demo.time);}
        await waitFor(()=>!video.seeking&&Math.abs(video.currentTime-demo.time)<.04,valid);
        video.pause();$('demo-status').textContent=demo.note;
        if(demo.mode){
          await waitFor(()=>$('sign-status').textContent!=='读取中',valid);
          if(!$('sign-evidence').children.length)$('demo-status').textContent=demo.note+' 当前证据不可用，请查看标牌状态。';
        }
      }catch(e){if(local===requestId&&e.message!=='cancelled')$('demo-status').textContent='示例未就绪：'+e.message;}
    };
    $('demo-buttons').append(button);
  }
});

// Prototype summary mirrors already time-gated evidence; it makes no driving decision.
window.addEventListener('DOMContentLoaded', () => {
  const panel=document.createElement('section');
  panel.className='installation';panel.id='driving-summary';
  panel.innerHTML='<h2>驾驶观察摘要 <small>离线原型</small></h2><p>随回放更新已有证据；未分析不等于没有障碍物。</p><div class="installation-grid"><div><h3>目标与道路</h3><p id="summary-perception"></p><p id="summary-road-state"></p></div><div><h3>标牌证据</h3><p id="summary-sign-state"></p><div id="summary-sign-items"></div></div><div><h3>几何与驾驶判断</h3><p>米制车距：未知<br>车道中心偏移：未知<br>当前有效限速：未知<br>通行状态：未知</p><small>内参为实验候选，车身外参未验证。</small></div></div>';
  document.querySelector('.transport').after(panel);
  const source=id=>document.getElementById(id);
  const set=(id,value)=>{const node=source(id);if(node.textContent!==value)node.textContent=value;};
  const update=()=>{
    if(video.seeking){set('summary-perception','视频定位中');set('summary-road-state','视频定位中，道路观察暂不可用。');set('summary-sign-state','视频定位中');source('summary-sign-items').replaceChildren();delete source('summary-sign-items').dataset.snapshot;return;}
    set('summary-perception',source('pred-frame')?.textContent||'当前时段未分析');
    set('summary-road-state',source('pred-road-state')?.textContent||'当前没有道路预测；本车道未确认。');
    const mode=source('sign-mode');
    set('summary-sign-state',(mode?mode.selectedOptions[0].textContent+' · ':'')+(source('sign-status')?.textContent||'无证据'));
    const texts=Array.from(source('sign-evidence')?.children||[],node=>node.textContent);
    const target=source('summary-sign-items');
    if(JSON.stringify(texts)!==target.dataset.snapshot){
      target.replaceChildren(...texts.map(text=>{const p=document.createElement('p');p.textContent=text;return p;}));
      target.dataset.snapshot=JSON.stringify(texts);
    }
  };
  for(const id of ['pred-frame','pred-road-state','sign-status','sign-evidence']){
    const node=source(id);if(node)new MutationObserver(update).observe(node,{childList:true,subtree:true,characterData:true});
  }
  source('sign-mode')?.addEventListener('change',update);
  for(const name of ['seeking','seeked','timeupdate'])video.addEventListener(name,update);
  window.addEventListener('session-loading',()=>{
    set('summary-perception','正在切换会话');set('summary-sign-state','正在切换会话');
    set('summary-road-state','正在切换会话，道路观察暂不可用。');
    source('summary-sign-items').replaceChildren();delete source('summary-sign-items').dataset.snapshot;
  });
  update();
});
fetch('/api/sessions').then(r=>{if(!r.ok)throw Error('会话列表读取失败');return r.json();}).then(list=>{sessions=list;fillSelect('vehicle',new Map(list.map(s=>[s.profile?.vehicleId||'unknown',s.profile?.vehicleName||'未记录车辆'])),'全部车辆');$('vehicle').onchange();if(list.length)selectSession(list[0].id);else{$('title').textContent='没有录制会话';$('status').textContent='请检查服务器 --root 目录';}}).catch(e=>{$('status').textContent=e.message;});
