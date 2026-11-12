(() => {
  const el=id=>document.getElementById(id), video=el('video');
  const kinds={missed_object:'目标漏检',false_object:'目标误检',wrong_lane:'车道错误',blur:'画面模糊',other:'其他'};
  const states={open:'待复核',confirmed:'已确认',dismissed:'已排除'};
  const panel=document.createElement('section');
  panel.className='installation reviews';
  panel.innerHTML=`<div class="review-toolbar"><h2>问题帧复核 <small id="review-count"></small></h2><button id="review-mark" disabled>标记当前帧</button><a id="review-export" hidden download="reviews.json">导出 JSON</a></div>
    <div id="review-message" role="status"></div>
    <form id="review-editor" hidden><fieldset id="review-fields"><div class="review-edit-grid"><div><img id="review-preview" alt="问题帧原画"><p id="review-time"></p></div><div>
    <fieldset class="review-kinds"><legend>问题类型</legend>${Object.entries(kinds).map(([key,label])=>`<label><input name="review-kind" type="checkbox" value="${key}">${label}</label>`).join('')}</fieldset>
    <label>复核状态<select id="review-state">${Object.entries(states).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></label>
    <label>备注<textarea id="review-notes" maxlength="2000" rows="3"></textarea></label>
    <div class="review-toolbar"><button type="submit">保存复核记录</button><button id="review-discard" type="button">取消编辑</button></div></div></div></fieldset></form>
    <div class="review-filters"><label>问题类型<select id="review-kind-filter"><option value="">全部类型</option>${Object.entries(kinds).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></label><label>复核状态<select id="review-state-filter"><option value="">全部状态</option>${Object.entries(states).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></label><button id="review-refresh">刷新列表</button></div>
    <div id="review-list"></div>`;
  document.querySelector('.perception').after(panel);
  let session=null, generation=0, records=[], draft=null, busy=false, listRequest=0;
  const stamp=t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${(t%60).toFixed(3).padStart(6,'0')}`;
  const endpoint=()=>`/api/reviews/${encodeURIComponent(session)}`;
  const imageUrl=id=>`/review-image/${encodeURIComponent(session)}/${id}.png`;
  function newId() {
    const bytes=crypto.getRandomValues(new Uint8Array(16));
    bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
    const hex=[...bytes].map(b=>b.toString(16).padStart(2,'0')).join('');
    return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
  }
  const message=text=>{el('review-message').textContent=text;};
  async function api(url,payload) {
    const response=await fetch(url,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
    const body=await response.json();if(!response.ok) throw Error(body.error||`请求失败 (${response.status})`);return body;
  }
  function discard() {
    draft=null;window.reviewDirty=false;el('review-editor').hidden=true;el('review-preview').removeAttribute('src');
  }
  function canReplace() {return !draft||confirm('放弃尚未保存的复核编辑？');}
  function edit(record, preview) {
    if(!canReplace())return;
    video.pause();
    draft=record;
    window.reviewDirty=true;
    el('review-preview').src=preview;
    el('review-time').textContent=`${record.revision?'原始帧':'选取时刻'} ${stamp(record.frameTime??record.time)}${record.revision?` · 版本 ${record.revision}`:''}`;
    panel.querySelectorAll('[name="review-kind"]').forEach(input=>input.checked=record.kinds.includes(input.value));
    el('review-notes').value=record.notes;
    el('review-state').value=record.state;
    el('review-editor').hidden=false;
    message('');
  }
  function render() {
    const type=el('review-kind-filter').value,state=el('review-state-filter').value;
    const visible=records.filter(r=>(!type||r.kinds.includes(type))&&(!state||r.state===state));
    el('review-count').textContent=`${records.length} 条 · 待复核 ${records.filter(r=>r.state==='open').length}`;
    const list=el('review-list');list.replaceChildren();
    if(!visible.length){list.textContent=records.length?'没有匹配记录':'暂无复核记录';return;}
    for(const record of visible) {
      const row=document.createElement('article');row.className='review-row';
      const link=document.createElement('a');link.href=imageUrl(record.id);link.target='_blank';link.rel='noopener';link.title='查看原始帧';
      const img=document.createElement('img');img.src=link.href;img.alt=`原始帧 ${stamp(record.frameTime)}`;img.loading='lazy';link.append(img);
      const body=document.createElement('div');body.className='review-body';
      const title=document.createElement('strong');title.textContent=`${stamp(record.frameTime)} · ${record.kinds.map(k=>kinds[k]).join('、')}`;
      const info=document.createElement('p');info.textContent=`${states[record.state]} · ${record.prediction?.frame?'已关联预测':'无对应预测'}${record.sourceChanged?' · 原录像已变化':''}`;
      const notes=document.createElement('p');notes.className='review-note';notes.textContent=record.notes||'无备注';
      const actions=document.createElement('div');actions.className='review-toolbar';
      const jump=document.createElement('button');jump.textContent='跳转视频';jump.disabled=record.sourceChanged;
      jump.onclick=()=>{video.pause();window.dispatchEvent(new CustomEvent('review-jump',{detail:{sessionId:session,time:record.frameTime,runId:record.prediction?.runId||'',predictionView:record.predictionView||'raw',showCandidates:record.showCandidates!==false}}));video.scrollIntoView({block:'center',behavior:'smooth'});};
      const change=document.createElement('button');change.textContent='编辑复核';change.disabled=busy;
      change.onclick=()=>edit({...record},imageUrl(record.id));
      actions.append(jump,change);body.append(title,info,notes,actions);row.append(link,body);list.append(row);
    }
  }
  async function refresh() {
    if(!session)return;
    const gen=generation, seq=++listRequest;
    try {const value=await api(endpoint());if(gen!==generation||seq!==listRequest)return;records=value;render();}
    catch(error){if(gen===generation&&seq===listRequest)message(error.message);}
  }
  el('review-mark').onclick=()=>{
    if(!session||video.readyState<2||video.seeking){message('视频尚未就绪');return;}
    video.pause();
    const preview=document.createElement('canvas');preview.width=video.videoWidth;preview.height=video.videoHeight;
    preview.getContext('2d').drawImage(video,0,0);
    edit({id:newId(),time:video.currentTime,runId:el('pred-history').value||null,
      predictionView:el('pred-view').disabled?'raw':el('pred-view').value,showCandidates:el('pred-candidates').checked,
      kinds:[],notes:'',state:'open'},preview.toDataURL('image/png'));
  };
  el('review-discard').onclick=()=>{if(canReplace())discard();};
  el('review-editor').onsubmit=async event=>{
    event.preventDefault();if(!draft||busy)return;
    const selected=[...panel.querySelectorAll('[name="review-kind"]:checked')].map(input=>input.value);
    if(!selected.length){message('至少选择一个问题类型');return;}
    const gen=generation;
    const payload={id:draft.id,action:draft.revision?'update':'create',revision:draft.revision,time:draft.time,runId:draft.runId,
      kinds:selected,notes:el('review-notes').value,state:el('review-state').value,
      predictionView:draft.predictionView||'raw',showCandidates:draft.showCandidates!==false};
    busy=true;el('review-fields').disabled=true;el('review-mark').disabled=true;render();message('正在保存…');
    try {
      const saved=await api(endpoint(),payload);
      if(gen!==generation)return;
      discard();message(`已保存 · 原始帧 ${stamp(saved.frameTime)}`);await refresh();
    } catch(error){if(gen===generation)message(error.message);}
    finally{if(gen===generation){busy=false;el('review-fields').disabled=false;el('review-mark').disabled=!video.videoWidth;render();}}
  };
  ['review-kind-filter','review-state-filter'].forEach(id=>el(id).onchange=render);
  el('review-refresh').onclick=refresh;
  window.addEventListener('beforeunload',event=>{if(window.reviewDirty){event.preventDefault();event.returnValue='';}});
  window.addEventListener('session-loading',()=>{generation++;listRequest++;session=null;records=[];busy=false;discard();render();message('');el('review-mark').disabled=true;el('review-fields').disabled=false;el('review-export').hidden=true;});
  window.addEventListener('session-selected',event=>{session=event.detail.id;el('review-export').href=endpoint();el('review-export').hidden=false;refresh();});
  ['loadeddata','seeked','emptied'].forEach(name=>video.addEventListener(name,()=>{el('review-mark').disabled=busy||!session||video.readyState<2||video.seeking;}));
})();
