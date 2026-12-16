'use strict';
let data, selected, originalDraft, edited=false, busy=false, zoom=100, drag=null, loading=0;
const $=id=>document.getElementById(id);
const labels={pending:'待执行',in_progress:'进行中',awaiting_user:'待用户验收',blocked:'待解决',completed:'已有完成记录',not_applicable:'本方案不适用',stale:'变更后待复核'};
const esc=text=>String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function notice(text,error=false){$('notice').hidden=!text;$('notice').className='notice'+(error?' error':'');$('notice').textContent=text;}
async function request(path,body){
  const options=body?{method:'POST',headers:{'Content-Type':'application/json','X-Workflow-Token':document.querySelector('meta[name=workflow-token]').content},body:JSON.stringify(body)}:{};
  const response=await fetch(path,options);const result=await response.json();if(!response.ok)throw new Error(result.error||'读取失败，请刷新重试');return result;
}
function title(id){return data.stages.find(s=>s.id===id)?.title||id;}
function boardFields(){
  const controller=data.state.delivery.purchased.find(p=>p.id==='controller');
  const show=$('hardware-form').value==='development_board'&&selected==='solution';
  $('board-fields').hidden=!show;
  for(const id of ['board-model','board-revision','board-source','board-notes']){
    const field=$(id);
    field.required=show;
    field.readOnly=!!controller?.locked&&['board-model','board-revision'].includes(id);
  }
  $('custom-pcb').disabled=data.state.revision!==data.current_revision||!show;
  if(!show)$('custom-pcb').checked=true;
  $('scope').disabled=data.state.revision!==data.current_revision||!$('custom-pcb').checked;
  if(!$('custom-pcb').checked)$('scope').value='interface_only';
}
function deliveryDraft(){
  const old=data.state.delivery, form=$('hardware-form').value;
  const delivery={...old,form,custom_pcb:$('custom-pcb').checked,rationale:$('rationale').value.trim()};
  const scope=$('scope').value;
  if(old.test_scope||scope!==(delivery.custom_pcb?'target_pcb':'interface_only'))delivery.test_scope=scope;
  if(form==='development_board'){
    const controller=old.purchased.find(p=>p.id==='controller');
    const board={id:'controller',locked:false,...controller,model:$('board-model').value.trim(),
      revision:$('board-revision').value.trim(),source:$('board-source').value.trim(),note:$('board-notes').value.trim()};
    delivery.purchased=controller?old.purchased.map(p=>p.id==='controller'?board:p):[...old.purchased,board];
  }else if(old.form==='development_board'){
    delivery.purchased=old.purchased.filter(p=>p.id!=='controller');
  }
  return delivery;
}
function formValue(){
  return {base_revision:data.state.revision,stage:selected,areas:[...document.querySelectorAll('#areas input:checked')].map(e=>e.value),note:$('change-note').value.trim(),configuration:selected==='solution'?{
    delivery:deliveryDraft(),
    firmware:{generate:$('generate').checked,reference:$('reference').checked,modification:$('modification').value,runnable:$('runnable').checked}
  }:null};
}
function renderGraph(){
  const stages=data.stages, active=stages.filter(s=>s.status!=='not_applicable');
  const inactive=stages.filter(s=>s.status==='not_applicable');
  const levels=new Map(), ancestors=new Map(), columns=[];
  function level(stage){
    if(levels.has(stage.id))return levels.get(stage.id);
    const parents=stage.dependencies.map(key=>active.find(s=>s.id===key));
    const col=parents.length?1+Math.max(...parents.map(level)):0;
    ancestors.set(stage.id,new Set(parents.flatMap(p=>[p.id,...ancestors.get(p.id)])));
    levels.set(stage.id,col);
    (columns[col]??=[]).push(stage);
    return col;
  }
  active.forEach(level);
  // Align the firmware lane with digital tests when the PCB feeds two branches.
  if(active.some(s=>s.id==='electrical')){
    const design=columns[levels.get('circuit')];
    if(design.length===2&&design[1].id==='firmware')design.reverse();
  }
  const ordered=[...columns.flat(),...inactive];
  $('stage-jump').innerHTML=ordered.map(s=>`<option value="${s.id}">${esc(s.title)} · ${labels[s.status]}</option>`).join('');
  $('stage-jump').value=selected;
  const badge=s=>s.assembly?`${s.assembly.parts} 个位号 · 工艺待确认`:s.plan?`${s.plan.pads} 个焊盘 · ${s.plan.steps} 项待测`:s.study?`${s.study.cases} 个工况 · ${s.study.review.length} 个待复核`:labels[s.status];
  const button=s=>`<button type="button" class="node ${s.status}${s.id===selected?' selected':''}" data-stage="${s.id}" aria-pressed="${s.id===selected}"><span>${esc(s.title)}</span><span class="state">${badge(s)}</span></button>`;
  $('nodes').innerHTML=columns.map(col=>`<div class="flow-column">${col.map(button).join('')}</div>`).join('');
  $('inactive').hidden=!inactive.length;
  $('inactive').innerHTML=inactive.length?'<strong>本方案不适用</strong>'+inactive.map(button).join(''):'';
  for(const node of document.querySelectorAll('.node')){
    node.addEventListener('click',()=>selectStage(node.dataset.stage));
  }
  // Draw only direct prerequisites; transitive dependencies remain in the inspector.
  const node=id=>document.querySelector(`#nodes [data-stage="${id}"]`);
  let edges='<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="currentColor"/></marker></defs>';
  for(const stage of active){
    const parents=stage.dependencies.filter(dep=>!stage.dependencies.some(other=>ancestors.get(other).has(dep)));
    for(const dep of parents){
      const a=node(dep),b=node(stage.id);
      const ax=a.offsetLeft+a.offsetWidth,ay=a.offsetTop+a.offsetHeight/2,bx=b.offsetLeft-8;
      const long=levels.get(stage.id)-levels.get(dep)>1;
      const port=(parents.indexOf(dep)-(parents.length-1)/2)*(parents.length>2?20:28);
      const by=b.offsetTop+b.offsetHeight/2+port;
      const lane=ay>=240?447:33;
      const clear=long&&columns.slice(levels.get(dep)+1,levels.get(stage.id)).flat().every(r=>{
        const obstacle=node(r.id);
        return ay<obstacle.offsetTop-12||ay>obstacle.offsetTop+obstacle.offsetHeight+12;
      });
      const path=long?`M${ax} ${ay} h12 V${clear?ay:lane} H${bx-10} V${by} H${bx}`:
          `M${ax} ${ay} H${(ax+bx)/2} V${by} H${bx}`;
      edges+=`<path data-from="${dep}" data-to="${stage.id}" d="${path}" marker-end="url(#arrow)"/>`;
    }
  }
  $('edges').innerHTML=edges;
}
function selectStage(id){
  if(edited){$('stage-jump').value=selected;notice('当前修改尚未保存，请先保存，或使用“刷新记录”放弃草稿。');return;}
  selected=id;renderGraph();renderDetail();showDetail();locateStage();
}
function syncLocation(){
  const url=new URL(location.href);
  if(data.state.revision===data.current_revision)url.searchParams.delete('revision');
  else url.searchParams.set('revision',String(data.state.revision));
  if(['electrical','bench','physical','pcb','assembly','manufacturing'].includes(selected)&&!$('detail').hidden)url.searchParams.set('stage',selected);
  else url.searchParams.delete('stage');
  if(url.href!==location.href)history.replaceState(null,'',url);
}
function showDetail(){
  $('detail').hidden=false;$('open-detail').setAttribute('aria-expanded','true');
  $('detail').focus({preventScroll:true});
  if(data)syncLocation();
}
function closeDetail(){
  $('detail').hidden=true;$('open-detail').setAttribute('aria-expanded','false');
  syncLocation();
  document.querySelector(`[data-stage="${selected}"]`)?.focus({preventScroll:true});
}
function setZoom(value){
  const canvas=$('canvas'),old=zoom;zoom=Number(value);
  const center=(canvas.scrollLeft+canvas.clientWidth/2)/old;
  $('graph-size').className='graph-size zoom-'+zoom;$('zoom').value=String(zoom);
  canvas.scrollLeft=center*zoom-canvas.clientWidth/2;
}
function locateStage(){
  const node=document.querySelector(`#nodes [data-stage="${selected}"]`);
  if(!node){$('inactive').scrollIntoView({block:'nearest'});return;}
  const x=node.offsetLeft,y=node.offsetTop,canvas=$('canvas'),scale=zoom/100;
  canvas.scrollLeft=(x+88)*scale-canvas.clientWidth/2;
  canvas.scrollTop=(y+40)*scale-canvas.clientHeight/2;
}
function evidenceLink(e,i,rev,stage){
  const suffix=e.path.split('.').pop().toLowerCase();
  const fileType=new Map(Object.entries({bin:'BIN',elf:'ELF',zip:'ZIP',csv:'CSV',epcb2:'PCB',tsv:'TSV',eprj3:'EPRJ3',ipc:'IPC'})).get(suffix);
  const download=fileType?' download="v'+rev+'-'+stage+'-'+e.sha256.slice(0,12)+'.'+suffix+'"':' target="_blank" rel="noopener"';
  return `<li><a href="/artifact/${rev}/${stage}/${i}"${download}>${esc(e.description)}${fileType?' · 下载 '+fileType:''}</a><small>v${rev} · SHA256 ${esc(e.sha256.slice(0,12))}…</small></li>`;
}
function renderDetail(){
  const s=data.stages.find(r=>r.id===selected);const state=data.state;
  let html=`<span class="status-tag ${s.status}">${labels[s.status]}</span><h2>${esc(s.title)}</h2><p class="note">${esc(s.note)}</p>`;
  if(s.stale_reason)html+=`<p class="error">${esc(s.stale_reason)}</p>`;
  const assembly=data.stages.find(r=>r.id==='assembly')?.assembly;
  if(assembly&&['pcb','assembly','manufacturing'].includes(selected)){
    const label=state.revision===data.current_revision?'查看装配与钢网':'查看历史装配与钢网';
    html+=`<div class="study-link"><a href="/assembly/${state.revision}/">${label} <span aria-hidden="true">→</span></a>
      <small>${assembly.smd} SMD + ${assembly.tht} THT · ${assembly.paste_beyond_mask} 个钢网开口超出阻焊</small></div>`;
  }
  const plan=data.stages.find(r=>r.id==='bench')?.plan;
  if(plan&&['pcb','bench','electrical','physical'].includes(selected)){
    const label=state.revision===data.current_revision?'查看板面测点与验收单':'查看历史测点与验收单';
    html+=`<div class="study-link"><a href="/bench/${state.revision}/">${label} <span aria-hidden="true">→</span></a>
      <small>${plan.pads} 个焊盘 · ${plan.vias} 个过孔 · ${plan.steps} 项计划，非实测记录</small></div>`;
  }
  const records=data.stages.find(r=>r.id==='bench')?.scope;
  if(plan&&records?.total&&['electrical','bench','physical','pcb'].includes(selected)){
    html+=`<div class="study-link"><a href="/scope/${state.revision}/">查看波形与测点读数 <span aria-hidden="true">→</span></a>
      <small>参考 ${records.reference} 份 · 仪器声明 ${records.instrument} 份 · 待复核 ${records.review} 份 · 资料不足 ${records.insufficient} 份</small></div>`;
  }
  if(s.study){
    const href='/circuit/'+state.revision+'/';
    const where=state.revision===data.current_revision?'查看交互波形':'查看历史波形';
    html+=`<div class="study-link"><a href="${href}">${where}与实板测点 <span aria-hidden="true">→</span></a>
      <small>v${state.revision} · PCB ${esc(s.study.pcb)}</small></div>`;
    if(s.blockers.length)html+='<h3>待复核工况</h3><ol class="study-items">'+s.blockers.map((b,i)=>{
      const cut=b.indexOf('：');
      return `<li><a href="${href}#${encodeURIComponent(s.study.review[i])}">${esc(b.slice(0,cut))}</a><br>${esc(b.slice(cut+1))}</li>`;
    }).join('')+'</ol>';
  }else if(s.blockers.length)html+=`<h3>${['stale','not_applicable'].includes(s.status)?'历史记录中的待办':'待解决事项'}</h3><ul class="blockers">${s.blockers.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>`;
  if(selected==='solution'){
    const items=data.forms[state.delivery.form].deliverables;
    html+=`<h3>交付范围</h3><ul class="purchased">${(state.delivery.custom_pcb?items:items.slice(0,2)).map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`;
    if(!state.delivery.custom_pcb)html+='<p class="muted">直接集成采购板，需验证连接、装配及实板功能。</p>';
    html+='<h3>已有 / 采购硬件</h3><ul class="purchased">'+state.delivery.purchased.map(p=>`<li>${esc(p.model)}${p.revision?' · '+esc(p.revision):''}${p.locked?' · 已锁定':''}<br><span class="muted">${esc(p.note)}</span></li>`).join('')+'</ul>';
  }
  html+=s.status==='stale'||s.status==='not_applicable'?'<h3>历史产物与证据（不计入当前通过）</h3>':'<h3>本阶段产物与证据</h3>';
  html+=s.evidence.length?`<ul class="evidence">${s.evidence.map((e,i)=>evidenceLink(e,i,state.revision,s.id)).join('')}</ul>`:'<p class="muted">尚无已归档产物；完成实际执行后由宿主导入。</p>';
  if(s.dependencies.length)html+=`<p class="muted">关联阶段：${s.dependencies.map(title).map(esc).join('、')}</p>`;
  $('stage-content').innerHTML=html;$('change-note').value=s.note;$('form-error').textContent='';
  $('areas').innerHTML='<legend>这次修改影响什么</legend>'+Object.entries(data.areas).map(([key,value])=>`<label class="check"><input type="checkbox" name="area" value="${key}">${esc(value)}</label>`).join('');
  $('hardware-editor').hidden=selected!=='solution';
  $('hardware-form').innerHTML=Object.entries(data.forms).map(([k,v])=>`<option value="${k}">${esc(v.title)}</option>`).join('');
  $('hardware-form').value=state.delivery.form;$('custom-pcb').checked=state.delivery.custom_pcb;
  $('rationale').value=state.delivery.rationale;$('generate').checked=state.firmware.generate;$('reference').checked=state.firmware.reference;$('modification').value=state.firmware.modification;
  $('runnable').checked=state.firmware.runnable;
  $('impact').textContent='先选择影响范围，可预览哪些阶段需要复核。';
  const historical=state.revision!==data.current_revision;
  for(const input of $('edit-form').querySelectorAll('input,textarea,select,button'))input.disabled=historical;
  if(historical)$('impact').textContent='正在查看历史版本，修改请先切换到当前版本。';
  $('rationale').required=selected==='solution';
  const board=state.delivery.form==='development_board'?state.delivery.purchased.find(p=>p.id==='controller'):null;
  $('board-model').value=board?.model||'';$('board-revision').value=board?.revision||'';
  $('board-source').value=board?.source||'';$('board-notes').value=board?.note||'';
  $('scope').value=state.delivery.test_scope||(state.delivery.custom_pcb?'target_pcb':'interface_only');
  boardFields();
  originalDraft=JSON.stringify(formValue());
  $('detail').scrollTop=0;
}
function render(){
  const state=data.state;$('project-title').textContent=state.project.title;
  $('connection').textContent='本地工程 · 已连接';
  $('flow-note').textContent=data.stages.some(s=>s.id==='electrical'&&s.status!=='not_applicable')?
    '测试对象：嘉立创 EDA 目标 PCB。局部电路分析与数字自测并行；制造审核需同时核对电路问题和适用的验收记录。':
    data.stages.find(s=>s.id==='agent_test').dependencies.includes('pcb')?
    '测试对象：嘉立创 EDA 目标 PCB。先检查候选板，再进行自测与适用的用户验收；制造和实板另行审核。':
    (state.delivery.custom_pcb?'测试对象：仅接口行为。定制板定稿前还需核对目标 PCB。':'直接集成采购板：核对版本、连接与供电，完成适用的接口和实板验证。');
  $('revision').innerHTML=[...data.history].reverse().map(h=>`<option value="${h.revision}">版本 ${h.revision}${h.revision===data.current_revision?' · 当前':''}</option>`).join('');$('revision').value=state.revision;
  $('hardware-summary').textContent=state.delivery.custom_pcb?data.forms[state.delivery.form].title:'直接集成成品开发板';
  $('firmware-summary').textContent=`${state.firmware.generate?'生成固件':'不生成固件'} / ${state.firmware.reference?'参考源码':'无参考源码'} / ${{unspecified:'未约定（只读）',forbidden:'只读',allowed:'允许修改',not_applicable:'不适用'}[state.firmware.modification]}`;
  const next=data.stages.find(s=>['awaiting_user','blocked','stale'].includes(s.status))||data.stages.find(s=>s.status==='pending');
  if(['electrical','bench','assembly'].includes(selected)&&!data.stages.some(s=>s.id===selected))selected='pcb';
  if(!data.stages.some(s=>s.id===selected))selected=next?.id||'delivery';
  $('next-action').textContent=next?next.title+' · '+labels[next.status]:'当前记录已完成';
  $('next-action').disabled=!next;
  $('next-action').onclick=next?()=>selectStage(next.id):null;
  $('history-list').innerHTML=[...data.history].reverse().map(h=>`<div class="history-row"><button data-revision="${h.revision}" type="button">v${h.revision}</button><p>${esc(h.event.note)}${h.event.affected?.length?'<br><span class="muted">待复核：'+h.event.affected.map(title).map(esc).join('、')+'</span>':''}</p><small>${esc(new Date(h.created_at).toLocaleString('zh-CN',{hour12:false}))}</small></div>`).join('');
  for(const button of document.querySelectorAll('[data-revision]'))button.addEventListener('click',()=>load(Number(button.dataset.revision)));
  renderGraph();renderDetail();syncLocation();
}
async function load(revision){
  if(edited){$('revision').value=data.state.revision;notice('请先保存当前草稿，或使用“刷新记录”放弃草稿。');return;}
  const ticket=++loading;
  try{
    const snapshot=await request('/api/state'+(revision?'?revision='+revision:''));
    if(ticket!==loading)return;
    if(edited){$('revision').value=data.state.revision;return;}
    const returning=!data&&['electrical','bench','pcb','physical','assembly','manufacturing'].includes(selected);
    data=snapshot;render();
    if(returning){showDetail();locateStage();}
    notice(revision&&revision!==data.current_revision?'正在查看历史版本，修改请切换到当前版本。':'');
  }catch(error){if(ticket===loading){$('connection').textContent='连接中断';notice(error.message,true);}}
}
function draftChanged(){
  edited=JSON.stringify(formValue())!==originalDraft;
  $('form-error').textContent='';
  $('impact').textContent=edited?'草稿已修改，保存前可预览复核影响。':'先选择影响范围，可预览哪些阶段需要复核。';
  if(!edited)notice('');
}
$('edit-form').addEventListener('input',draftChanged);
$('edit-form').addEventListener('change',draftChanged);
$('hardware-form').addEventListener('change',()=>{
  if($('hardware-form').value!=='development_board')$('scope').value='target_pcb';
  boardFields();
});
$('custom-pcb').addEventListener('change',()=>{
  $('scope').value=$('custom-pcb').checked?'target_pcb':'interface_only';boardFields();
});
$('reference').addEventListener('change',()=>{$('modification').value=$('reference').checked?'unspecified':'not_applicable';});
$('preview').addEventListener('click',async()=>{
  const draft=formValue();
  try{const result=await request('/api/preview',draft);
    if(JSON.stringify(formValue())!==JSON.stringify(draft))return;
    $('impact').textContent=result.affected.length?'需复核：'+result.affected.map(title).join('、')+'。现有文件保留，尚未执行修改。':'仅记录说明，不使现有技术证据失效。';$('form-error').textContent='';}
  catch(error){$('form-error').textContent=error.message;}
});
$('edit-form').addEventListener('submit',async event=>{
  event.preventDefault();if(busy)return;busy=true;$('save').disabled=true;
  try{const result=await request('/api/change',formValue());edited=false;await load();notice(`已保存版本 ${result.revision}，修改请求等待宿主实施；旧版本与证据已保留。`);}
  catch(error){$('form-error').textContent=error.message;}
  finally{busy=false;$('save').disabled=data.state.revision!==data.current_revision;}
});
$('refresh').addEventListener('click',()=>{edited=false;notice('');load();});
$('revision').addEventListener('change',()=>load(Number($('revision').value)));
$('configure').addEventListener('click',()=>selectStage('solution'));
$('stage-jump').addEventListener('change',()=>selectStage($('stage-jump').value));
$('open-detail').addEventListener('click',showDetail);
$('close-detail').addEventListener('click',closeDetail);
$('zoom').addEventListener('change',()=>setZoom($('zoom').value));
$('fit-flow').addEventListener('click',()=>{
  const available=$('canvas').clientWidth-4;
  setZoom([125,100,80,65,60,50,40,25,15].find(value=>2240*value/100<=available)||15);
  $('canvas').scrollLeft=0;$('canvas').scrollTop=0;
});
$('locate-stage').addEventListener('click',locateStage);
$('skip-detail').addEventListener('click',event=>{event.preventDefault();showDetail();});
$('detail').addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();closeDetail();}});
$('canvas').addEventListener('pointerdown',event=>{
  if(event.button!==0||event.target.closest('button'))return;
  const canvas=$('canvas');drag={id:event.pointerId,x:event.clientX,y:event.clientY,left:canvas.scrollLeft,top:canvas.scrollTop};
  canvas.setPointerCapture(event.pointerId);canvas.classList.add('panning');
});
$('canvas').addEventListener('pointermove',event=>{
  if(!drag||event.pointerId!==drag.id)return;
  $('canvas').scrollLeft=drag.left+drag.x-event.clientX;$('canvas').scrollTop=drag.top+drag.y-event.clientY;
});
function stopPan(){drag=null;$('canvas').classList.remove('panning');}
$('canvas').addEventListener('pointerup',stopPan);$('canvas').addEventListener('pointercancel',stopPan);
$('canvas').addEventListener('keydown',event=>{
  if(event.target!==$('canvas'))return;
  const delta={ArrowRight:200,ArrowLeft:-200};
  if(event.key in delta){event.preventDefault();$('canvas').scrollLeft+=delta[event.key];}
  if(event.key==='Home'){event.preventDefault();$('canvas').scrollLeft=0;}
  if(event.key==='End'){event.preventDefault();$('canvas').scrollLeft=$('canvas').scrollWidth;}
});
setInterval(async()=>{
  if(edited||busy||!data||data.state.revision!==data.current_revision)return;
  const ticket=loading;
  try{const latest=await request('/api/state');if(edited||busy||ticket!==loading||data.state.revision!==data.current_revision)return;if(latest.current_revision!==data.current_revision){data=latest;render();notice('工程记录已更新。');}$('connection').textContent='本地工程 · 已连接';}
  catch{$('connection').textContent='连接中断 · 请启动本地服务';}
},5000);
$('stage-content').addEventListener('click',event=>{
  if(edited&&event.target.closest('a[href^="/circuit/"],a[href^="/bench/"],a[href^="/scope/"],a[href^="/assembly/"]')){
    event.preventDefault();notice('有未保存的修改。请先保存，或刷新记录放弃草稿。');$('form-error').textContent='有未保存的修改，请先保存或放弃草稿。';
  }
});
const route=new URLSearchParams(location.search);
if(['electrical','bench','physical','pcb','assembly','manufacturing'].includes(route.get('stage')))selected=route.get('stage');
load(Number(route.get('revision'))||undefined);
