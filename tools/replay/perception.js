(() => {
  const el = id => document.getElementById(id);
  const video = el('video');
  const canvas = document.createElement('canvas');
  canvas.id = 'perception-overlay';
  canvas.setAttribute('aria-label', '离线感知预测叠加');
  video.parentElement.append(canvas);
  const panel = document.createElement('section');
  panel.className = 'installation perception';
  panel.innerHTML = `
    <div class="perception-bar"><h2>离线感知 <small>YOLOP / YOLOX · 像素预测</small></h2>
    <label><input type="checkbox" id="pred-visible" checked>叠加</label>
    <label><input type="checkbox" id="pred-objects" checked>目标框</label>
    <label><input type="checkbox" id="pred-lanes" checked>车道线候选</label><label><input type="checkbox" id="pred-road" disabled>道路区域候选</label><label><input type="checkbox" id="pred-tracks" disabled>轨迹编号（实验）</label></div>
    <label>目标分类<select id="pred-label-mode"><option value="grouped">机动车合并</option><option value="model">模型原始分类</option></select></label>
    <div class="perception-bar"><label><input type="checkbox" id="pred-lane-shape" disabled>边界形状对照（黄：符合形状；紫：不符合，均未确认车道语义）</label></div>
    <div class="perception-bar"><label><input type="checkbox" id="pred-attention" disabled>画面位置与道路证据（实验）</label></div>
    <div id="pred-attention-state" role="status">实验关闭；颜色不代表本车道或风险</div>
    <div id="pred-frame" role="status">未分析</div>
    <div id="pred-road-state" role="status">当前没有道路预测；本车道未确认。</div>
    <div id="pred-stability" role="status"></div>
    <div id="pred-cones" role="status"></div>
    <label>分析结果<select id="pred-history"><option value="">暂无结果</option></select></label>
    <div class="perception-bar"><button id="pred-refine" disabled>生成优化对照</button><label>预测版本<select id="pred-view" disabled><option value="refined">优化候选</option><option value="raw">原始预测</option></select></label><label><input type="checkbox" id="pred-candidates" checked disabled>显示待确认框</label></div>
    <details><summary>新建分析任务</summary><form id="pred-form"><fieldset id="pred-fields" disabled>
    <div class="installation-grid">
    <label>分析模式<select id="pred-pipeline"><option value="combined">统一组合：车辆＋车道＋道路（实验）</option><option value="standard" selected>原有分析：目标＋车道（对照）</option></select></label>
    <p>组合任务生成位置与道路证据；标牌仅显示已有分析窗口，其他时段尚未分析。</p>
    <label>起始时间（秒）<input id="pred-start" type="number" min="0" max="86400" value="0" step="any" required><button id="pred-current" type="button">选取当前时刻</button></label>
    <label>时长（秒）<input id="pred-seconds" type="number" min="1" max="60" value="30" required></label>
    <label>抽样频率<select id="pred-fps"><option value="2">2 fps</option><option value="5" selected>5 fps</option><option value="10">10 fps</option><option value="15">15 fps</option></select></label>
    <label>目标置信度 <output id="pred-confidence">0.35</output><input id="pred-threshold" type="range" min="0.1" max="0.9" step="0.05" value="0.35"></label>
    <label>车道区域上界（画面高度 %）<input id="pred-top" type="number" min="0" max="80" value="35" required></label>
    <label>车道区域下界（画面高度 %）<input id="pred-bottom" type="number" min="20" max="100" value="88" required></label>
    </div><div class="installation-actions"><button type="submit" id="pred-run">开始分析</button><button type="button" id="pred-cancel" disabled>取消任务</button></div>
    </fieldset></form></details><div class="perception-bar"><span id="pred-job" role="status"></span><a id="pred-export" hidden download="predictions.json">下载结果 JSON</a></div>`;
  document.querySelector('.transport').after(panel);
  let session = null, generation = 0, timer, result = null, active = null, selected = '', loading = 0;
  const states = {queued:'排队中', running:'分析中', complete:'完成', cancelled:'已取消', failed:'失败', interrupted:'已中断'};
  const clock = t => `${Math.floor(t/60)}:${String(Math.floor(t%60)).padStart(2,'0')}`;
  function objectLabel(object) {
    if (object.classId === 9) return '交通灯候选（未核实）';
    if (el('pred-label-mode').value === 'grouped' && [2,5,7].includes(object.classId)) {
      return object.reason ? '机动车（待确认）' : '机动车';
    }
    return object.displayLabel || object.label;
  }
  const uncertain = object => !!object.reason || object.classId === 9;
  async function request(url, payload) {
    const token = payload ? await request('/api/request-token') : null;
    const response = await fetch(url, payload ? {method:'POST', headers:{'Content-Type':'application/json','X-Replay-Token':token.token}, body:JSON.stringify(payload)} : {});
    if (!response.ok) {
      const text = await response.text();
      let error; try { error = JSON.parse(text).error; } catch {}
      throw new Error(error || `请求失败 (${response.status})`);
    }
    return response.json();
  }
  function endpoint() { return `/api/perception/${encodeURIComponent(session)}`; }
  function clear() {
    el('pred-cones').textContent='';
    result = null;
    el('pred-lane-shape').disabled=true;el('pred-lane-shape').checked=false;
    el('pred-attention').disabled=true;el('pred-attention').checked=false;
    el('pred-attention-state').textContent='实验关闭；颜色不代表本车道或风险';
    el('pred-road').disabled=true;
    el('pred-tracks').disabled=true;el('pred-tracks').checked=false;
    el('pred-refine').disabled=true;el('pred-view').disabled=true;el('pred-candidates').disabled=true;
    canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
    el('pred-frame').textContent = '当前时段未分析';
    el('pred-road-state').textContent='当前没有道路预测；本车道未确认。';
    el('pred-stability').textContent='';
    el('pred-export').hidden = true;
  }
  async function choose(id, seek) {
    const gen = generation, load = ++loading;
    selected = id; clear();
    if (!id) return;
    try {
      const value = await request(`${endpoint()}/${id}`);
      if (gen !== generation || load !== loading) return;
      result = value;
      el('pred-lane-shape').disabled=!value.laneShapePolicy;
      el('pred-attention').disabled=!value.attentionPolicy || !!value.postprocess;
      el('pred-road').disabled=!value.roadContextPolicy;
      el('pred-tracks').disabled=!value.trackingPolicy;
      el('pred-refine').disabled=!!value.readOnlyExperiment || !!value.postprocess || !!value.trackingPolicy || !!value.attentionPolicy || value.status!=='complete';
      el('pred-view').disabled=!value.postprocess;el('pred-candidates').disabled=!value.postprocess;
      el('pred-export').href = `${endpoint()}/${id}`;
      el('pred-export').hidden = false;
      if (seek && value.frames.length) {
        // Browser seek time is rounded to microseconds; stay just inside the frame.
        const jump = () => { if(gen === generation && load === loading) video.currentTime = value.frames[0].time + .001; };
        if(video.readyState) jump(); else video.addEventListener('loadedmetadata', jump, {once:true});
      }
      draw(video.currentTime);
    } catch (error) { if (gen === generation && load === loading) el('pred-job').textContent = error.message; }
  }
  async function refresh() {
    const gen = generation;
    clearTimeout(timer);
    try {
      const jobs = await request(endpoint());
      if (gen !== generation) return;
      const previous = active;
      active = jobs.find(j => ['queued','running'].includes(j.status));
      el('pred-cancel').disabled = !active;
      el('pred-run').disabled = !!active;
      const message = active || jobs[0];
      el('pred-job').textContent = message ? `${states[message.status] || message.status} · ${message.processedFrames} 帧${active ? ` · ${Math.round(message.progress*100)}%` : ''}${message.error ? ` · ${message.error}` : ''}` : '暂无分析任务';
      const ready = jobs.filter(j => ['complete','cancelled'].includes(j.status) && j.processedFrames);
      const select = el('pred-history');
      select.replaceChildren(new Option('不加载结果', ''));
      for (const job of ready) select.add(new Option(`${job.displayName ? job.displayName+' · ' : job.postprocess?'优化对照 · ':''}${clock(job.params.start)}–${clock(job.params.start+job.params.seconds)} · ${job.params.fps} fps · ${states[job.status]} · ${new Date(job.createdAt).toLocaleString()}`, job.id));
      let next = selected;
      if (previous && ready.some(j => j.id === previous.id)) next = previous.id;
      if (!selected && !result && ready.length && !previous) next = ready.find(j=>!j.explicitSelectionOnly)?.id || ''; 
      select.value = next;
      if (next !== selected) await choose(next, !!previous);
      if (active) timer = setTimeout(refresh, 1500);
    } catch (error) { if (gen === generation) { el('pred-job').textContent = error.message; timer = setTimeout(refresh, 4000); } }
  }
  function draw(t) {
    el('pred-cones').textContent='';
    el('pred-road-state').textContent='当前没有对应道路预测；本车道未确认。';
    el('pred-stability').textContent='';
    const attention=!!result?.attentionPolicy && !result.postprocess && el('pred-attention').checked;
    // Use one query clock for seeks and frame callbacks. Browser mediaTime is
    // microsecond-rounded and can fall just before the stored exact sample PTS.
    if(attention) t=video.currentTime;
    el('pred-attention-state').textContent=attention?'当前无有效位置/道路证据':'实验关闭；颜色不代表本车道或风险';
    const rect = video.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const width = Math.round(rect.width*dpr), height = Math.round(rect.height*dpr);
    if (canvas.width !== width || canvas.height !== height) { canvas.width=width; canvas.height=height; }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,rect.width,rect.height);
    if (!result || !video.videoWidth) return;
    if(video.seeking || video.readyState < 2) {el('pred-frame').textContent='视频定位中';el('pred-road-state').textContent='视频定位中，道路观察暂不可用。';return;}
    if (result.imageSize[0] !== video.videoWidth || result.imageSize[1] !== video.videoHeight) {
      el('pred-frame').textContent = '画面尺寸不匹配，已隐藏预测';el('pred-road-state').textContent='画面尺寸不匹配，道路观察不可用。'; return;
    }
    const frames = result.frames;
    let lo=0, hi=frames.length;
    while (lo<hi) { const mid=(lo+hi)>>1; if(frames[mid].time<t) lo=mid+1; else hi=mid; }
    let frame=frames[lo];
    if (lo>0 && (!frame || t-frames[lo-1].time < frame.time-t)) frame=frames[lo-1];
    if(attention) frame=frames[lo]?.time===t?frames[lo]:frames[lo-1];
    const delta = frame ? Math.abs(t-frame.time) : Infinity;
    if (!frame || t < result.params.start || t >= result.params.start+result.params.seconds || (attention ? t>=frame.time+.3 : delta > Math.min(.3, .5/result.params.fps+.04))) {
      el('pred-frame').textContent='当前时刻无对应预测'; return;
    }
    const refined=!!result.postprocess && el('pred-view').value==='refined';
    const objects=refined?frame.objects:(frame.rawObjects||frame.objects);
    const candidates=refined?(frame.candidates||[]):[];
    const visible=objects.concat(el('pred-candidates').checked?candidates:[]);
    const evidence=attention && frame.attentionEvidence;
    const validEvidence=evidence && evidence.sourceTime===frame.time && evidence.items.length===objects.length && evidence.items.every((item,i)=>item.objectIndex===i);
    const itemFor=object=>validEvidence?evidence.items[objects.indexOf(object)]:null;
    const colorFor=object=>itemFor(object)?(itemFor(object).imagePosition==='center'?'#ffb300':'#00bfff'):(uncertain(object)?'#d2d9de':'#ffdc54');
    if(validEvidence) {
      const count=key=>evidence.items.filter(i=>i.roadSupport===key).length;
      el('pred-attention-state').textContent=`证据 ${frame.time.toFixed(3)} s · 中央 ${evidence.items.filter(i=>i.imagePosition==='center').length} / 其他 ${evidence.items.filter(i=>i.imagePosition!=='center').length} · 道路：直接 ${count('direct')} / 下方 ${count('below_only')} / 未知 ${count('unknown')} / 未评估 ${count('not_evaluated')}。橙=画面中央，蓝=其他；不是本车道或风险，未知目标仍保留。`;
    }
    const sampleRate=result.params.fps<1?`每 ${Number((1/result.params.fps).toFixed(2))} 秒抽样`:`${result.params.fps} fps 抽样`;
    const laneNotRun=String(result.analysisCoverage?.lanes||'').startsWith('not_run');
    const laneText=laneNotRun?'本结果未分析车道线':frame.lanes.length?`有 ${frame.lanes.length} 处线形候选，可能含箭头或路缘`:'本帧未检出线形候选，不代表道路没有标线';
    const roadText=frame.roadContext?.polygons?.length?'有道路区域候选':frame.roadContext?'本帧未检出道路区域候选':'本结果未提供道路区域';
    el('pred-road-state').textContent=`${laneText}；${roadText}。本车道、路口连接和可行驶路径均未确认。`;
    if(result.segmentationStabilityPolicy){
      const stability=frame.segmentationStability;
      const percent=v=>v==null?'未知':`${(v*100).toFixed(0)}%`;
      el('pred-stability').textContent=stability?.status==='observed'?`相邻预测画面重叠：标线 ${percent(stability.lane?.iou)} · 道路 ${percent(stability.road?.iou)} · 间隔 ${stability.gapSeconds.toFixed(3)} s。未补偿车辆运动，重叠低不等于识别错误，高也不代表车道正确。`:'相邻预测重叠未知：首帧或时间中断，不延续旧值。';
    }
    el('pred-frame').textContent=`${sampleRate} · 预测 ${frame.time.toFixed(2)} s · 偏差 ${Math.round(delta*1000)} ms · ${objects.length} 个目标${refined?` / ${candidates.length} 个待确认框`:''} · ${frame.lanes.length} 处车道线候选`;
    if(result.conePolicy) {
      const count=objects.filter(o=>o.classId===result.conePolicy.classId).length;
      el('pred-cones').textContent=`锥桶实验：本帧 ${count} 个候选；仅覆盖部分橙色锥桶，黑白设施和隔离板可能漏检。未检出不代表道路畅通，尚未部署手机。`;
      const overlap=objects.filter(o=>o.classId===result.conePolicy.classId && o.vehicleOverlapEvidence?.status==='vehicle_overlap').length;
      if(overlap) el('pred-cones').textContent+=` 其中 ${overlap} 个与车辆高度重叠，可能是尾灯误报或前景锥桶，仍保留待复核。`;
    }
    if(result.trackingPolicy && el('pred-tracks').checked) {
      const vehicles=objects.filter(o=>[2,5,7].includes(o.classId));
      const assigned=vehicles.filter(o=>o.trackId).length;
      el('pred-frame').textContent+=` · 机动车已关联 ${assigned} / 未关联 ${vehicles.length-assigned}`;
    }
    if (!el('pred-visible').checked) return;
    const scale=Math.min(rect.width/video.videoWidth,rect.height/video.videoHeight);
    const w=video.videoWidth*scale,h=video.videoHeight*scale,x=(rect.width-w)/2,y=(rect.height-h)/2;
    ctx.save(); ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();
    if(el('pred-road').checked && frame.roadContext) {
      ctx.fillStyle='rgba(70,180,100,.22)';ctx.beginPath();
      for(const ring of frame.roadContext.polygons) {ring.forEach(([px,py],i)=>i?ctx.lineTo(x+px*w,y+py*h):ctx.moveTo(x+px*w,y+py*h));ctx.closePath();}
      ctx.fill('evenodd');
    }
    if (el('pred-lanes').checked) {
      ctx.fillStyle='rgba(0,240,225,.6)';
      for(const [index,polygon] of frame.lanes.entries()) {
        const shape=frame.laneShapeEvidence?.polygonShapes?.[index];
        ctx.fillStyle=el('pred-lane-shape').checked&&shape?(shape.accepted?'rgba(255,215,0,.6)':'rgba(255,70,200,.6)'):'rgba(0,240,225,.6)';
        ctx.beginPath();polygon.forEach(([px,py],i)=>i?ctx.lineTo(x+px*w,y+py*h):ctx.moveTo(x+px*w,y+py*h));ctx.closePath();ctx.fill();
      }
    }
    if(el('pred-objects').checked) {
      ctx.font='12px "Microsoft YaHei", sans-serif';ctx.lineWidth=2;
      for(const object of visible) {
        const [a,b,c,d]=object.box, xx=x+a*w, yy=y+b*h;
        ctx.setLineDash(uncertain(object)?[4,4]:[]);ctx.strokeStyle=colorFor(object);ctx.strokeRect(xx,yy,(c-a)*w,(d-b)*h);
      }
      ctx.setLineDash([]);
      const occupied=[];
      for(const object of visible) {
        const [a,b,c,d]=object.box, xx=x+a*w, yy=y+b*h;
        const track=result.trackingPolicy && el('pred-tracks').checked && [2,5,7].includes(object.classId) ? (object.trackId ? ` #${object.trackId}` : '（未关联）') : '';
        const item=itemFor(object), support=item?` · ${{direct:'道路直接',below_only:'下方道路',unknown:'道路未知',not_evaluated:'未评估'}[item.roadSupport]}`:'';
        const label=`${objectLabel(object)}${track} ${Math.round(object.score*100)}%${support}`, tw=ctx.measureText(label).width+8;
        const tx=Math.max(x,Math.min(xx,x+w-tw));
        // Pack labels independently of boxes so dense traffic remains legible.
        for(let row=0;row<8;row++) {
          const below=[2,3,5,7].includes(object.classId);
          const preferred=below?y+d*h+3+row*21:yy-20-row*21;
          const ty=below&&preferred+19>y+h-35?y+d*h-20-row*21:preferred;
          if(ty<y || ty+19>y+h-35) continue;
          if(occupied.some(r=>tx<r.x+r.w+2 && tx+tw+2>r.x && ty<r.y+21 && ty+21>r.y)) continue;
          occupied.push({x:tx,y:ty,w:tw});
          ctx.fillStyle=colorFor(object);ctx.fillRect(tx,ty,tw,19);ctx.fillStyle='#171b19';ctx.fillText(label,tx+4,ty+14);
          break;
        }
      }
    }
    ctx.restore();
  }
  window.addEventListener('session-loading', () => {
    generation++; loading++;clearTimeout(timer);session=null;active=null;selected='';clear();
    el('pred-fields').disabled=true;el('pred-history').replaceChildren(new Option('正在读取…',''));
  });
  window.addEventListener('session-selected', event => {
    session=event.detail.id;el('pred-fields').disabled=!event.detail.hasVideo;
    el('pred-start').value=0; refresh();
  });
  el('pred-history').addEventListener('change', event=>choose(event.target.value,true));
  el('pred-refine').onclick=async()=>{
    const gen=generation, parent=selected;el('pred-refine').disabled=true;
    try {
      const job=await request(endpoint(),{action:'refine',runId:parent});
      if(gen!==generation)return;
      if(selected!==parent){await refresh();return;}
      el('pred-view').value='refined';await refresh();await choose(job.id,false);el('pred-history').value=job.id;
    }catch(error){if(gen===generation){el('pred-job').textContent=error.message;el('pred-refine').disabled=!!result?.postprocess;}}
  };
  window.addEventListener('review-jump',async event=>{
    if(event.detail.sessionId!==session)return;
    const gen=generation;
    el('pred-view').value=event.detail.predictionView==='raw'?'raw':'refined';
    el('pred-candidates').checked=event.detail.showCandidates!==false;
    el('pred-history').value=event.detail.runId;
    await choose(event.detail.runId,false);
    if(gen===generation&&(!event.detail.requestCurrent||event.detail.requestCurrent()))video.currentTime=event.detail.time+.001;
  });
  el('pred-current').onclick=()=>{el('pred-start').value=video.currentTime.toFixed(2);};
  el('pred-threshold').oninput=()=>{el('pred-confidence').value=el('pred-threshold').value;};
  el('pred-form').onsubmit=async event=>{
    event.preventDefault();const gen=generation;el('pred-run').disabled=true;
    try {
      const job=await request(endpoint(),{pipeline:el('pred-pipeline').value,start:+el('pred-start').value,seconds:+el('pred-seconds').value,fps:+el('pred-fps').value,threshold:+el('pred-threshold').value,roiTop:+el('pred-top').value/100,roiBottom:+el('pred-bottom').value/100});
      if(gen===generation) {active=job;refresh();}
    } catch(error) { if(gen===generation) {el('pred-job').textContent=error.message;el('pred-run').disabled=false;} }
  };
  el('pred-cancel').onclick=async()=>{
    const gen=generation;
    try {await request(endpoint(),{action:'cancel',id:active.id});if(gen===generation) refresh();}
    catch(error) {if(gen===generation) el('pred-job').textContent=error.message;}
  };
  ['pred-lane-shape','pred-attention','pred-visible','pred-objects','pred-lanes','pred-road','pred-tracks','pred-view','pred-candidates','pred-label-mode'].forEach(id=>el(id).onchange=()=>draw(video.currentTime));
  ['seeking','seeked','loadedmetadata','timeupdate'].forEach(name=>video.addEventListener(name,()=>draw(video.currentTime)));
  new ResizeObserver(()=>draw(video.currentTime)).observe(video);
  if(video.requestVideoFrameCallback) {
    const tick=(_,metadata)=>{draw(metadata.mediaTime);video.requestVideoFrameCallback(tick);};
    video.requestVideoFrameCallback(tick);
  }
})();
