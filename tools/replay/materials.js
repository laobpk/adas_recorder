(() => {
  let selection=null, generation=0, timer=null;
  async function api(url, body){
    const response=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
    const value=await response.json();if(!response.ok)throw Error(value.error||`请求失败 (${response.status})`);return value;
  }
  function download(record){
    const url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));
    const link=document.createElement('a');link.href=url;link.download=`intrinsics-${record.id}.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function refresh(serial){
    if(!selection?.record)return;
    const value=await api(`/api/materials/${encodeURIComponent(selection.session)}`);if(serial!==generation)return;
    const images=value.images.filter(r=>r.revisionId===selection.record.id),runs=value.runs.filter(r=>r.revisionId===selection.record.id);
    $('material-state').textContent=`版本 ${selection.record.id.slice(0,8)} · ${images.filter(r=>r.kind==='mount').length} 张安装照片 · ${images.filter(r=>r.kind==='board').length} 张标定图片`;
    $('material-gallery').replaceChildren();
    for(const record of images){
      const figure=document.createElement('figure'),link=document.createElement('a'),img=document.createElement('img'),caption=document.createElement('figcaption');
      img.src=`/media/${encodeURIComponent(selection.session)}/${record.file}`;img.alt=record.name;img.loading='lazy';link.href=img.src;link.target='_blank';link.rel='noopener';link.append(img);
      caption.textContent=`${record.kind==='mount'?'安装':'棋盘'} · ${record.width}×${record.height} · ${record.name}`;figure.append(link,caption);$('material-gallery').append(figure);
    }
    $('intrinsics-results').replaceChildren();
    const labels={running:'求解中',candidate:'候选内参 · 待独立实拍验证',needs_more_data:'需补拍',failed:'求解失败'};
    for(const run of runs){
      const block=document.createElement('div');block.className='intrinsic-result';
      const heading=document.createElement('h2');heading.textContent=`${labels[run.status]||run.status} · ${new Date(run.createdAt).toLocaleString('zh-CN')}`;block.append(heading);
      const info=document.createElement('p');info.textContent=run.error||(run.warnings||[]).join('；');block.append(info);
      if(run.rmsPx!=null){const stats=document.createElement('p');stats.textContent=`训练 RMS ${run.rmsPx.toFixed(3)} px · 留出验证最大误差 ${Math.max(...run.holdoutErrorsPx).toFixed(3)} px · 画面覆盖 ${(run.coverageFraction*100).toFixed(1)}%`;block.append(stats);}
      if(run.acceptedImages){const count=document.createElement('p');count.textContent=`有效图片 ${run.acceptedImages.length} · 未采用 ${run.rejectedImages.length}`;block.append(count);}
      if(run.status!=='running'){const button=document.createElement('button');button.textContent='导出结果 JSON';button.onclick=()=>download(run);block.append(button);}
      $('intrinsics-results').append(block);
    }
    const running=runs.some(r=>r.status==='running');$('solve-intrinsics').disabled=running;
    if(running)timer=setTimeout(()=>refresh(serial).catch(e=>{$('solve-status').textContent=e.message;}),2000);
  }
  window.addEventListener('session-loading',()=>{generation++;clearTimeout(timer);selection=null;$('material-fields').disabled=true;$('material-gallery').replaceChildren();$('intrinsics-results').replaceChildren();});
  window.addEventListener('installation-selected',event=>{
    selection=event.detail;generation++;clearTimeout(timer);const serial=generation;
    $('material-fields').disabled=!selection.record;$('upload-status').textContent='';$('solve-status').textContent='';$('material-files').value='';$('material-gallery').replaceChildren();$('intrinsics-results').replaceChildren();$('material-state').textContent='先保存安装档案';
    $('pipeline-confirmed').checked=false;$('camera-label').value='';$('board-square').value='';
    refresh(serial).catch(error=>{if(serial===generation)$('upload-status').textContent=error.message;});
  });
  $('upload-material').onclick=async()=>{
    if(!selection?.record)return;const serial=generation,session=selection.session,revisionId=selection.record.id,kind=$('material-kind').value,files=Array.from($('material-files').files);
    if(!files.length){$('upload-status').textContent='请选择图片';return;}
    $('material-fields').disabled=true;let successes=0;const failures=[];
    for(const file of files){
      if(serial!==generation)break;
      try{
        if(file.size>8*1024*1024)throw Error('超过8 MB');
        const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
        await api(`/api/materials/${encodeURIComponent(session)}`,{revisionId,kind,name:file.name,base64:encoded});successes++;
      }catch(error){failures.push(`${file.name}: ${error.message}`);}
      if(serial===generation)$('upload-status').textContent=`已归档 ${successes}/${files.length}`;
    }
    if(serial===generation){$('material-fields').disabled=false;$('upload-status').textContent=`已归档 ${successes}/${files.length}${failures.length?'；'+failures.join('；'):''}`;await refresh(serial).catch(e=>{$('upload-status').textContent=e.message;});}
  };
  $('intrinsics-form').onsubmit=async event=>{
    event.preventDefault();if(!selection?.record)return;const serial=generation;
    $('solve-intrinsics').disabled=true;$('solve-status').textContent='提交中…';
    try{
      await api(`/api/intrinsics/${encodeURIComponent(selection.session)}`,{revisionId:selection.record.id,columns:Number($('board-columns').value),rows:Number($('board-rows').value),squareMm:Number($('board-square').value),cameraLabel:$('camera-label').value,pipelineConfirmed:$('pipeline-confirmed').checked});
      if(serial===generation){$('solve-status').textContent='已提交本地求解';await refresh(serial);}
    }catch(error){if(serial===generation){$('solve-status').textContent=error.message;$('solve-intrinsics').disabled=false;}}
  };
})();
