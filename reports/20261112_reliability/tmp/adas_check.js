
const video=document.getElementById('video');
const canvas=document.getElementById('hud');
const ctx=canvas.getContext('2d');
const toggle=document.getElementById('toggle');
const status=document.getElementById('status');
const sessionSelect=document.getElementById('session');
const rateSelect=document.getElementById('rate');
const MAX_LAYER_AGE=3.0;

let enabled=true,current=null,controller=null,requestGen=0,latestGen=0,lastFetch=-99,pendingTime=null;
let requestCount=0,responseCount=0,responseTimes=[],sessionToken=0,inFlight=false;

function draw(){
  requestAnimationFrame(draw);
  canvas.width=video.videoWidth||canvas.width;
  canvas.height=video.videoHeight||canvas.height;
  if(!enabled){ctx.clearRect(0,0,canvas.width,canvas.height);return;}
  // A layer older than MAX_LAYER_AGE is not shown as if it were current.
  if(current&&Math.abs(video.currentTime-current.time)>MAX_LAYER_AGE){current=null;clearLayer();}
  const rate=Number(rateSelect.value);
  if(video.readyState>=2&&Math.abs(video.currentTime-lastFetch)>=rate) request(video.currentTime);
  if(current) drawText();
}

function clearLayer(){ctx.clearRect(0,0,canvas.width,canvas.height);}

function request(time){
  if(!Number.isFinite(time)) return;
  if(inFlight){pendingTime=time;return;}
  const session=sessionSelect.value;
  const gen=++requestGen;
  latestGen=gen;
  inFlight=true;
  lastFetch=time;
  requestCount++;
  if(controller) controller.abort();
  controller=new AbortController();
  const token=controller;
  const started=performance.now();
  fetch(`/api/adas/frame?session=${encodeURIComponent(session)}&time=${time.toFixed(3)}`,{signal:token.signal})
    .then(r=>{if(!r.ok) throw new Error('HTTP '+r.status);return r.json();})
    .then(data=>{
      if(gen!==latestGen) return;                       // a newer request owns the screen
      if(data.session!==session) throw new Error('session mismatch');
      if(!Number.isFinite(data.time)) throw new Error('invalid time');
      current=data;
      responseCount++;
      responseTimes.push(performance.now());
      if(responseTimes.length>10) responseTimes.shift();
      const hz=responseTimes.length>1?(responseTimes.length-1)/((responseTimes[responseTimes.length-1]-responseTimes[0])/1000):0;
      const age=Math.max(0,video.currentTime-data.time);
      status.textContent=`${data.time.toFixed(1)}s · ${data.computeMs}ms · 完成 ${hz.toFixed(1)}Hz · 源龄 ${age.toFixed(1)}s`;
    })
    .catch(error=>{
      if(error.name==='AbortError') return;
      if(gen!==latestGen) return;
      current=null;clearLayer();
      status.textContent='不可用：'+error.message;
    })
    .finally(()=>{
      inFlight=false;
      if(pendingTime!==null&&gen===latestGen){
        const next=pendingTime;pendingTime=null;
        if(Math.abs(next-lastFetch)>=0.05)request(next);
      }
    });
}

function drawText(){
  const d=current;if(!d)return;
  const w=canvas.width,h=canvas.height;
  ctx.clearRect(0,0,w,h);
  ctx.lineWidth=Math.max(2,w/700);
  for(const row of d.lanes||[]){ctx.strokeStyle='#35e0ff';for(const [x1,x2] of row.runs){ctx.beginPath();ctx.moveTo(x1*w,row.y*h);ctx.lineTo(x2*w,row.y*h);ctx.stroke();}}
  const box=(x1,y1,x2,y2,color,label)=>{ctx.strokeStyle=color;ctx.strokeRect(x1*w,y1*h,(x2-x1)*w,(y2-y1)*h);ctx.fillStyle=color;ctx.font=`${Math.max(12,w/70)}px system-ui`;ctx.fillText(label,x1*w+2,y1*h-4);};
  for(const v of d.vehicles||[]) box(v.box[0],v.box[1],v.box[2],v.box[3],'#5dff8a',`${v.label} ${(v.score*100)|0}%`);
  for(const p of d.people||[]) box(p.box[0],p.box[1],p.box[2],p.box[3],p.label==='行人'?'#ffa53d':'#ff5df0',`${p.label} ${(p.score*100)|0}%`);
  for(const l of d.lights||[]) box(l.box[0],l.box[1],l.box[2],l.box[3],{red:'#ff3b3b',green:'#2bff88',yellow:'#ffd53d'}[l.colour]||'#fff',`红绿灯 ${{red:'红',green:'绿',yellow:'黄'}[l.colour]||'?'}`);
  for(const c of d.cones||[]) box(c.box[0],c.box[1],c.box[2],c.box[3],'#ffd23f',`锥桶 ${(c.score*100)|0}%`);
  ctx.fillStyle='rgba(8,14,20,0.72)';ctx.fillRect(10,10,Math.min(430,w*0.4),92);
  ctx.font=`${Math.max(14,w/60)}px system-ui`;ctx.fillStyle='#e8f0f7';ctx.fillText('LDW',20,34);
  let i=0;
  for(const side of ['left','right']){
    const s=(d.ldw||{})[side];if(!s)continue;
    const label={clear:'正常',near:'紧贴',crossed:'越界',unknown:'未知'}[s.status]||s.status;
    ctx.fillStyle=s.status==='crossed'?'#ff4d4d':s.status==='near'?'#ffb347':s.status==='clear'?'#57e389':'#8fa6b8';
    ctx.fillText(`${side==='left'?'左':'右'}：${label}${s.distancePx!==null?' '+s.distancePx.toFixed(0)+'px':''}`,20,62+i*26);i++;
  }
  if(!d.ldw||!Object.keys(d.ldw).length){ctx.fillStyle='#8fa6b8';ctx.fillText('无车道数据',20,62);}
  const preview=new URLSearchParams(location.search).get('warn');
  const near=preview==='near'||preview==='both'||['left','right'].some(side=>d.ldw&&d.ldw[side]&&d.ldw[side].status==='near');
  const crossed=preview==='crossed'||preview==='both'||['left','right'].some(side=>d.ldw&&d.ldw[side]&&d.ldw[side].crossedSustained);
  ctx.font=`${Math.max(16,w/55)}px system-ui`;
  let bannerY=12;
  if(near){ctx.fillStyle='rgba(255,150,40,0.9)';ctx.fillRect(w/2-170,bannerY,340,38);ctx.fillStyle='#1a1205';ctx.fillText('车道紧贴：偏离预警',w/2-150,bannerY+26);bannerY+=46;}
  if(crossed){ctx.fillStyle='rgba(230,30,30,0.92)';ctx.fillRect(w/2-150,bannerY,300,38);ctx.fillStyle='#fff';ctx.fillText('车道偏离提示',w/2-78,bannerY+26);}
  const x=w-230,y=12;ctx.fillStyle='rgba(8,14,20,0.72)';ctx.fillRect(x,y,220,60);
  ctx.font=`${Math.max(13,w/75)}px system-ui`;
  const limit=d.limit;let text='限速：—',color='#e8f0f7';
  if(limit){if(limit.stale){text=`限速：—（上次 ${limit.value}）`;color='#ffb347';}else{text='限速：'+limit.value;}}
  ctx.fillStyle=color;ctx.fillText(text,x+12,y+28);
  if(d.coneStatus==='history'||d.coneStatus==='history_empty'){
    ctx.fillStyle='#ffb347';ctx.fillText(`锥桶：历史回放 ${(d.coneSource&&d.coneSource.age!=null)?d.coneSource.age.toFixed(1)+'s 前':''}`,x+12,y+48);
  }else if(d.coneStatus==='unavailable'){
    ctx.fillStyle='#ff7b7b';ctx.fillText('锥桶：不可用',x+12,y+48);
  }
}

function reset(message){
  requestGen++;latestGen=requestGen;pendingTime=null;current=null;lastFetch=-99;
  if(controller){controller.abort();controller=null;}
  clearLayer();if(message)status.textContent=message;
}

function start(){
  enabled=!enabled;
  toggle.classList.toggle('on',enabled);
  toggle.textContent='ADAS：'+(enabled?'开':'关');
  if(enabled){lastFetch=-99;request(video.currentTime);}else{reset('已关闭');}
}
toggle.onclick=start;
toggle.classList.add('on');toggle.textContent='ADAS：开';status.textContent='准备中…';
video.addEventListener('loadedmetadata',()=>{lastFetch=-99;if(enabled)request(video.currentTime);});
video.addEventListener('seeked',()=>{if(enabled){lastFetch=-99;request(video.currentTime);}});
fetch('/api/sessions').then(r=>r.json()).then(list=>{
  sessionSelect.innerHTML=list.map(s=>`<option value="${s.id}">${s.id}</option>`).join('');
  const saved=localStorage.getItem('adasSession');if(saved&&list.some(s=>s.id===saved))sessionSelect.value=saved;
  if(sessionSelect.value){video.src='/video/'+sessionSelect.value;}
});
sessionSelect.onchange=()=>{
  localStorage.setItem('adasSession',sessionSelect.value);
  sessionToken++;
  reset('切换会话…');
  video.src='/video/'+sessionSelect.value;
};
document.getElementById('jump').onclick=()=>{video.currentTime=180;};
requestAnimationFrame(draw);
