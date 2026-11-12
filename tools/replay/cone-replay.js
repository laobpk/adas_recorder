/* Mobile experimental cones are reviewed on their source frame, never moved onto a later frame. */
(()=>{
 const player=document.getElementById('video'),panel=document.createElement('section');panel.className='gaps';panel.id='phone-cones';
 panel.innerHTML='<h2>手机锥桶实验</h2><p id="cone-summary"></p><label><input id="cone-enable" type="checkbox">查看手机锥桶候选（实验）</label><p id="cone-current"></p><button id="cone-inspect" disabled>查看对应源帧与锥桶候选</button><canvas id="cone-snapshot" hidden style="max-width:100%;height:auto"></canvas><p id="cone-note"></p><small>仅覆盖部分橙色锥桶，可能误认车灯或车身；空结果不代表没有障碍物。按源时间定位录像邻近帧，不作为当前画面或通行判断。</small>';
 document.querySelector('#phone-quality-summary').closest('section').after(panel);
 const summary=panel.querySelector('#cone-summary'),toggle=panel.querySelector('#cone-enable'),current=panel.querySelector('#cone-current'),button=panel.querySelector('#cone-inspect'),canvas=panel.querySelector('canvas'),note=panel.querySelector('#cone-note'),source=document.createElement('video');source.muted=true;source.preload='metadata';
 let session=null,request=0;
 function clear(){request++;source.onseeked=source.onloadeddata=source.onerror=null;source.removeAttribute('src');source.load();canvas.hidden=true;note.textContent='';}
 function record(){let found=null;const t=player.currentTime;for(const f of session?.coneQuality?.frames||[]){if(f.completed>t)break;found=f;}return found&&t-found.received<3?found:null;}
 function update(){const f=record();button.disabled=!toggle.checked||!session?.hasVideo||!f;current.textContent=!toggle.checked?'':f?`此时已完成采样：${f.boxes.length} 个实验候选 · 源时间 ${f.source.toFixed(3)}秒`:'此时没有未过期的已完成锥桶采样';}
 toggle.onchange=()=>{clear();update();};
 for(const event of ['seeking','timeupdate'])player.addEventListener(event,()=>{clear();update();});
 window.addEventListener('session-loading',()=>{session=null;toggle.checked=false;summary.textContent='';clear();update();});
 window.addEventListener('session-selected',e=>{session=e.detail;const q=session?.coneQuality;const states={not_recorded:'未记录',disabled:'关闭',no_samples:'开启但没有样本',sampled:'已记录实验样本',failed:'实验发生错误',invalid:'存在无效数据'};summary.textContent=q?`${states[q.status]||'未知'} · 有效采样 ${q.frames.length} · 错误 ${q.errors} · 无效 ${q.invalid}`:'没有锥桶日志信息';clear();update();});
 button.onclick=()=>{
  clear();const f=record();if(!toggle.checked||!f||!session?.hasVideo)return;const id=session.id,seq=request;note.textContent='定位源帧中…';
  const draw=()=>{if(seq!==request||session?.id!==id||!toggle.checked)return;const [w,h]=f.imageSize;
   if(!source.videoWidth||Math.abs(source.videoWidth/source.videoHeight-w/h)>.005){note.textContent='画面比例不匹配，已隐藏候选框';return;}
   canvas.width=w;canvas.height=h;const ctx=canvas.getContext('2d');ctx.drawImage(source,0,0,w,h);ctx.strokeStyle=ctx.fillStyle='#ff9b32';ctx.lineWidth=2;ctx.font='14px sans-serif';
   for(const [x1,y1,x2,y2,score] of f.boxes){ctx.strokeRect(x1*w,y1*h,(x2-x1)*w,(y2-y1)*h);ctx.fillText('锥桶候选 '+Math.round(score*100)+'%',Math.max(0,Math.min(w-140,x1*w)),Math.max(16,y1*h-4));}
   canvas.hidden=false;note.textContent=`固定源帧 · ${f.source.toFixed(3)}秒 · ${f.boxes.length}个候选；零候选也不能确认没有障碍物。`;
  };
  source.onerror=()=>{if(seq===request)note.textContent='源视频读取失败';};
  source.onloadeddata=()=>{if(seq!==request)return;source.onloadeddata=null;if(f.source<0||f.source>source.duration){note.textContent='源时间超出录像范围';return;}source.onseeked=draw;if(Math.abs(source.currentTime-f.source)<.001)draw();else source.currentTime=f.source;};
  source.src='/video/'+encodeURIComponent(id);source.load();
 };
})();
