(() => {
  const video=document.getElementById('video');
  const panel=document.createElement('section');panel.className='installation';
  panel.innerHTML='<div class="perception-bar"><h2>标牌观测 <small>实验</small></h2><label><input id="sign-visible" type="checkbox">显示证据</label><label>证据来源 <select id="sign-mode"><option value="ocr">原OCR观测</option><option value="joint">类型＋数字联合</option></select></label></div><div id="sign-status" role="status">未加载</div><div id="sign-evidence"></div>';
  document.querySelector('.perception').after(panel);
  const toggle=panel.querySelector('input'),status=panel.querySelector('#sign-status'),body=panel.querySelector('#sign-evidence');
  const mode=panel.querySelector('#sign-mode');
  mode.add(new Option('多来源归并','merged'));
  mode.add(new Option('连续证据与中断','temporal'));
  mode.parentElement.style.whiteSpace='nowrap';
  const exportLink=document.createElement('a');exportLink.id='sign-export';exportLink.hidden=true;
  exportLink.textContent='导出连续证据 JSON（已分析窗口）';panel.append(exportLink);
  let currentSession=null;
  window.addEventListener('session-loading',()=>{currentSession=null;exportLink.hidden=true;exportLink.removeAttribute('href');});
  window.addEventListener('session-selected',event=>{currentSession=event.detail.id;});
  let snapshots=[],jointSnapshots=[],generation=0,loading=false,error='',jointError='';
  let mergedSnapshots=[],mergedError='';
  let temporalSnapshots=[],temporalError='';
  const continuity={continued:'连续直接识别',new_sequence:'开始新的累计',spatial_reset:'当前仍识别到数字，空间匹配不足，累计重置',gap_reset:'采样间隔过长，累计重置',number_changed:'数字变化，累计重置'};
  const reasons={joint_candidate:'类型与数字共同支持（实验候选）',type_conflict:'未通过：全图/局部存在类型冲突',no_speed_type_evidence:'未通过：缺少限速类型支持',ocr_insufficient:'未通过：未读到可信数字',ocr_conflict:'未通过：数字读数冲突'};
  reasons.ambiguous_overlap_chain='未通过：重叠框归属不明确';
  reasons.no_joint_support='未通过：没有完整联合支持';
  reasons.temporal_ambiguity='未通过：前后目标对应不明确';
  function draw() {
    body.replaceChildren();
    exportLink.hidden=loading||!!temporalError||mode.value!=='temporal'||!temporalSnapshots.length||!currentSession;
    if(!exportLink.hidden){exportLink.href=`/api/temporal-sign-evidence/${encodeURIComponent(currentSession)}`;exportLink.download=`sign-evidence-${currentSession}.json`;}
    if(loading){status.textContent='读取中';return;}
    if(error && mode.value==='ocr'){status.textContent=error;return;}
    if(mode.value==='merged'&&mergedError){status.textContent=mergedError;return;}
    if(mode.value==='temporal'&&temporalError){status.textContent=temporalError;return;}
    if(mode.value==='joint'&&jointError){status.textContent=jointError;return;}
    const selected=mode.value==='temporal'?temporalSnapshots:mode.value==='merged'?mergedSnapshots:mode.value==='joint'?jointSnapshots:snapshots;
    if(!selected.length){status.textContent='本会话暂无标牌实验数据';return;}
    if(!toggle.checked){status.textContent='证据层已关闭';return;}
    if(video.seeking || video.readyState<2){status.textContent='视频定位中';return;}
    const t=video.currentTime;
    const snapshot=selected.filter(s=>s.time<=t).at(-1);
    if(!snapshot){status.textContent='当前时刻无标牌证据';return;}
    const items=snapshot.items.filter(item=>item.time<=t && t<item.expiresAt);
    const decisions=(snapshot.decisions||[]).filter(d=>d.time<=t&&t<d.expiresAt);
    status.textContent=items.length||decisions.length?'本车道适用性未确认 · 非当前有效限速':'当前无新鲜证据 · 历史观测已过期';
    if(mode.value==='temporal'&&t<snapshot.expiresAt){
      status.textContent='本车道适用性未确认 · 非当前有效限速';
      const summary=document.createElement('p');summary.textContent=snapshot.summary;body.append(summary);
      if(snapshot.sceneNote){
        const note=document.createElement('p');note.id='sign-branch-note';
        note.textContent=snapshot.sceneNote.text+'（场景解释，不是本帧自动识别结论）';body.append(note);
      }
      if(snapshot.conditionRecords?.length){
        const group=document.createElement('div');group.id='sign-conditions';
        for(const record of snapshot.conditionRecords){
          const row=document.createElement('p');
          const conditions=record.conditions.map(c=>`${c.value==='main_road'?'主路':c.value==='ramp'?'匝道':'条件待解释'}（用户场景备注）`).join('、')||'暂无绑定条件';
          row.textContent=`观测 ${record.observation.acceptedReading??'未通过'} → 条件：${conditions} → 本车适用性未知；有效限速未知。`;
          if(record.conditionAssessment?.status==='conflict')row.textContent+=' 条件冲突：同类条件存在不同取值，全部保留，未选择生效条件。';
          group.append(row);
        }
        body.append(group);
      }
      if(snapshot.spatialContext){
        const group=document.createElement('div');group.id='sign-spatial-context';
        const spatial=snapshot.spatialContext;
        if(!spatial.pairs.length){const row=document.createElement('p');row.textContent='当前采样未同时读到两块牌，暂无同帧位置比较。';group.append(row);}
        for(const pair of spatial.pairs){
          const row=document.createElement('p');
          row.textContent=`左侧 ${pair.leftValue} / 右侧 ${pair.rightValue}：横向相距 ${(pair.deltaX*100).toFixed(1)}% 画面宽，右牌相对左牌纵向偏移 ${(pair.deltaY*100).toFixed(1)}% 画面高（向下为正）；高度差为平均牌高的 ${pair.absoluteDeltaYInMeanHeights.toFixed(2)} 倍。`;
          group.append(row);
        }
        if(spatial.pairs.length){
          const row=document.createElement('p');row.textContent=spatial.observations.map(o=>`${o.value}距画面中线 ${(o.centerDistance*100).toFixed(1)}% 宽`).join('；')+'。位置用于辅助关联，不据居中程度选择有效限速。';group.append(row);
        }
        body.append(group);
      }
    }
    for(const item of items){
      const row=document.createElement('p');
      row.textContent=`读数 ${item.value} · ${item.count>=2?'重复观测':'单帧候选'} ${item.count} 帧 · ${item.time.toFixed(3)} s`+(mode.value==='ocr'?` · 附加原文：${item.supplementText.join(' / ')||'未可靠读出'}`:' · 联合证据');
      if(mode.value==='merged')row.textContent+=` · 画面目标 ${item.position} · ${item.sourceCount} 条来源（仅1帧）`;
      if(mode.value==='temporal')row.textContent+=` · ${continuity[item.continuity]||'累计状态未知'}`;
      body.append(row);
    }
    for(const decision of decisions){
      const row=document.createElement('p');
      row.textContent=`${decision.time.toFixed(3)} s · ${reasons[decision.reason]||'未知原因'}`+(mode.value==='temporal'?'':` · 模型标签：${decision.labels.join(' / ')||'无匹配'}`)+` · OCR数字：${decision.value??'未知'}`;
      if(mode.value==='merged')row.textContent+=` · 画面目标 ${decision.position} · ${decision.sourceCount} 条来源（不代表多帧确认）`;
      body.append(row);
    }
  }
  window.addEventListener('session-loading',()=>{generation++;snapshots=[];jointSnapshots=[];mergedSnapshots=[];temporalSnapshots=[];temporalError='';mergedError='';loading=false;error='';jointError='';toggle.checked=false;mode.value='ocr';draw();});
  window.addEventListener('session-selected',async event=>{
    const gen=++generation;snapshots=[];jointSnapshots=[];mergedSnapshots=[];temporalSnapshots=[];temporalError='';mergedError='';loading=true;error='';jointError='';draw();
    try{
      const response=await fetch(`/api/sign-evidence/${encodeURIComponent(event.detail.id)}`);
      const data=await response.json();if(!response.ok)throw new Error(data.error||'标牌证据读取失败');
      if(gen!==generation)return;snapshots=data.snapshots;
      try{
        const jointResponse=await fetch(`/api/joint-sign-evidence/${encodeURIComponent(event.detail.id)}`);
        const joint=await jointResponse.json();if(!jointResponse.ok)throw new Error(joint.error||'联合证据读取失败');
        if(gen!==generation)return;jointSnapshots=joint.snapshots;
      }catch(e){if(gen===generation)jointError=e.message;}
    }catch(e){if(gen===generation)error=e.message;}
    finally{
      if(gen===generation){
        try{
          const response=await fetch(`/api/merged-sign-evidence/${encodeURIComponent(event.detail.id)}`);
          const data=await response.json();if(!response.ok)throw new Error(data.error||'归并证据读取失败');
          if(gen===generation)mergedSnapshots=data.snapshots;
        }catch(e){if(gen===generation)mergedError=e.message;}
        finally{
          if(gen===generation){
            try{
              const response=await fetch(`/api/temporal-sign-evidence/${encodeURIComponent(event.detail.id)}`);
              const data=await response.json();if(!response.ok)throw new Error(data.error||'连续证据读取失败');
              if(gen===generation)temporalSnapshots=data.snapshots;
            }catch(e){if(gen===generation)temporalError=e.message;}
            finally{if(gen===generation){loading=false;draw();}}
          }
        }
      }
    }
  });
  toggle.addEventListener('change',draw);
  mode.addEventListener('change',draw);
  ['timeupdate','seeking','seeked','loadedmetadata'].forEach(name=>video.addEventListener(name,draw));
  if(video.requestVideoFrameCallback){const tick=()=>{draw();video.requestVideoFrameCallback(tick);};video.requestVideoFrameCallback(tick);}
})();
