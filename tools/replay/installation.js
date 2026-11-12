(() => {
  const fields=['heightM','offsetRightM','yawRightDeg','pitchDownDeg','rollClockwiseDeg'];
  let current=null, reference=null, generation=0;
  window.installationDirty=false;
  $('installation-form').addEventListener('input',()=>{window.installationDirty=true;});
  window.addEventListener('beforeunload',event=>{if(window.installationDirty){event.preventDefault();event.returnValue='';}});
  function fill(record){
    window.dispatchEvent(new CustomEvent('installation-selected',{detail:{session:current.id,record:record||null}}));
    const original=current.profile;
    $('install-vehicle').value=original?.vehicleId||record?.vehicleId||'';
    $('install-label').value=original?.mountLabel||record?.mountLabel||'';
    $('install-vehicle').disabled=!!original;$('install-label').readOnly=!!original;
    for(const field of fields)$(field).value=record?.measurements[field]??'';
    $('install-notes').value=record?.notes||'';reference=record?.referenceSeconds??null;
    $('reference-time').textContent=reference==null?'未选择':fmt(reference);
    $('installation-state').textContent=record?'草稿 · 未标定':'未建档 · 未标定';
    $('set-reference').disabled=!current.hasVideo;
    window.installationDirty=false;
  }
  function revisions(records){
    $('installation-history').replaceChildren();
    for(const record of records){
      const button=document.createElement('button');button.type='button';button.className='gap';
      button.textContent=`${new Date(record.createdAt).toLocaleString('zh-CN')} · ${record.vehicleName} · ${record.mountLabel} · ${record.id.slice(0,8)}`;
      button.onclick=()=>{if(window.installationDirty&&!confirm('放弃未保存修改，载入此版本？'))return;fill(record);if(reference!=null)seek(reference);$('install-message').textContent='已载入版本 · 未标定';};
      $('installation-history').append(button);
    }
    if(!records.length)$('installation-history').textContent='暂无版本';
  }
  window.addEventListener('session-loading',()=>{generation++;current=null;$('installation-fields').disabled=true;$('install-message').textContent='读取中…';});
  window.addEventListener('session-selected',async event=>{
    current=event.detail;const id=current.id, serial=++generation;
    try{
      const response=await fetch(`/api/installations/${encodeURIComponent(id)}`);if(!response.ok)throw Error('档案读取失败');
      const records=await response.json();if(serial!==generation)return;
      fill(records[0]);revisions(records);$('installation-fields').disabled=false;$('install-message').textContent='';
    }catch(error){if(serial===generation)$('install-message').textContent=error.message;}
  });
  $('set-reference').onclick=()=>{if(!current||video.readyState<2)return;video.pause();reference=video.currentTime;$('reference-time').textContent=fmt(reference);window.installationDirty=true;};
  $('installation-form').onsubmit=async event=>{
    event.preventDefault();if(!current)return;
    const id=current.id, serial=generation;
    const payload={vehicleId:$('install-vehicle').value,mountLabel:$('install-label').value,notes:$('install-notes').value,referenceSeconds:reference};
    for(const field of fields)payload[field]=$(field).value===''?null:Number($(field).value);
    $('installation-fields').disabled=true;$('install-message').textContent='保存中…';
    try{
      const response=await fetch(`/api/installations/${encodeURIComponent(id)}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      if(!response.ok)throw Error('保存失败，请检查数值范围、车辆及安装位置');
      const record=await response.json();if(serial!==generation)return;
      fill(record);$('install-message').textContent='已保存独立版本 · 待内参及外参验证';
      const list=await fetch(`/api/installations/${encodeURIComponent(id)}`);if(!list.ok)throw Error('已保存，但版本列表读取失败');
      const records=await list.json();if(serial===generation)revisions(records);
    }catch(error){if(serial===generation)$('install-message').textContent=error.message;}
    finally{if(serial===generation)$('installation-fields').disabled=false;}
  };
})();
