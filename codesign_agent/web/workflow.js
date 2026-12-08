'use strict';
let data, selected='user_test', edited=false, busy=false, zoom=100, drag=null;
const $=id=>document.getElementById(id);
const labels={pending:'待执行',in_progress:'进行中',awaiting_user:'待用户验收',blocked:'待解决',completed:'已有完成记录',not_applicable:'本方案不适用',stale:'变更后待复核'};
const positions={inventory:[40,120],requirements:[280,120],solution:[520,120],circuit:[760,120],firmware:[760,300],agent_test:[1000,120],user_test:[1240,120],pcb:[1240,300],manufacturing:[1480,210],physical:[1720,210],delivery:[1960,210]};
const esc=text=>String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function notice(text,error=false){$('notice').hidden=!text;$('notice').className='notice'+(error?' error':'');$('notice').textContent=text;}
async function request(path,body){
  const options=body?{method:'POST',headers:{'Content-Type':'application/json','X-Workflow-Token':document.querySelector('meta[name=workflow-token]').content},body:JSON.stringify(body)}:{};
  const response=await fetch(path,options);const result=await response.json();if(!response.ok)throw new Error(result.error||'读取失败，请刷新重试');return result;
}
function title(id){return data.stages.find(s=>s.id===id)?.title||id;}
function formValue(){
  return {base_revision:data.state.revision,stage:selected,areas:[...document.querySelectorAll('#areas input:checked')].map(e=>e.value),note:$('change-note').value.trim(),configuration:selected==='solution'?{
    delivery:{...data.state.delivery,form:$('hardware-form').value,custom_pcb:$('custom-pcb').checked,rationale:$('rationale').value.trim()},
    firmware:{generate:$('generate').checked,reference:$('reference').checked,modification:$('modification').value,runnable:$('runnable').checked}
  }:null};
}
function renderGraph(){
  $('stage-jump').innerHTML=data.stages.map(s=>`<option value="${s.id}">${esc(s.title)} · ${labels[s.status]}</option>`).join('');$('stage-jump').value=selected;
  let edges='<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="currentColor"/></marker></defs>';
  for(const stage of data.stages){for(const dep of stage.dependencies){
    const a=positions[dep],b=positions[stage.id];let path;
    const ax=a[0]+176,ay=a[1]+40,bx=b[0]-8,by=b[1]+40,mx=(ax+bx)/2;
    if(dep==='circuit'&&stage.id==='pcb')path=`M${ax} ${ay+16} H964 V420 H1216 V${by} H${bx}`;
    else if(dep==='user_test'&&stage.id==='delivery')path=`M${a[0]+88} ${a[1]} V58 H${b[0]+88} V${b[1]-8}`;
    else if(a[1]===b[1])path=`M${ax} ${ay} H${bx}`;
    else path=`M${ax} ${ay} H${mx} V${by} H${bx}`;
    edges+=`<path d="${path}" marker-end="url(#arrow)"/>`;
  }}
  $('edges').innerHTML=edges;
  $('nodes').innerHTML=data.stages.map(s=>`<button type="button" class="node ${s.status}${s.id===selected?' selected':''}" data-stage="${s.id}" aria-pressed="${s.id===selected}"><span>${esc(s.title)}</span><span class="state">${labels[s.status]}</span></button>`).join('');
  // Position nodes without inline styles so the document can keep a strict CSP.
  for(const node of document.querySelectorAll('.node')){
    node.addEventListener('click',()=>selectStage(node.dataset.stage));
  }
}
function selectStage(id){
  if(edited){$('stage-jump').value=selected;notice('当前修改尚未保存，请先保存，或使用“刷新记录”放弃草稿。');return;}
  selected=id;renderGraph();renderDetail();showDetail();locateStage();
}
function showDetail(){
  $('detail').hidden=false;$('open-detail').setAttribute('aria-expanded','true');
  $('detail').focus({preventScroll:true});
}
function closeDetail(){
  $('detail').hidden=true;$('open-detail').setAttribute('aria-expanded','false');
  document.querySelector(`[data-stage="${selected}"]`)?.focus({preventScroll:true});
}
function setZoom(value){
  const canvas=$('canvas'),old=zoom;zoom=Number(value);
  const center=(canvas.scrollLeft+canvas.clientWidth/2)/old;
  $('graph-size').className='graph-size zoom-'+zoom;$('zoom').value=String(zoom);
  canvas.scrollLeft=center*zoom-canvas.clientWidth/2;
}
function locateStage(){
  const [x,y]=positions[selected],canvas=$('canvas'),scale=zoom/100;
  canvas.scrollLeft=(x+88)*scale-canvas.clientWidth/2;
  canvas.scrollTop=(y+40)*scale-canvas.clientHeight/2;
}
function renderDetail(){
  const s=data.stages.find(r=>r.id===selected);const state=data.state;
  let html=`<span class="status-tag ${s.status}">${labels[s.status]}</span><h2>${esc(s.title)}</h2><p class="note">${esc(s.note)}</p>`;
  if(s.stale_reason)html+=`<p class="error">${esc(s.stale_reason)}</p>`;
  if(s.blockers.length)html+=`<h3>待解决事项</h3><ul class="blockers">${s.blockers.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>`;
  if(selected==='solution'){
    html+=`<h3>交付范围</h3><ul class="purchased">${data.forms[state.delivery.form].deliverables.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`;
    if(!state.delivery.custom_pcb)html+='<p class="muted">本方案直接集成成品板，不交付不存在的自设计PCB；仍需连接、装配及实板验证。</p>';
    html+='<h3>已有 / 采购硬件</h3><ul class="purchased">'+state.delivery.purchased.map(p=>`<li>${esc(p.model)}${p.locked?' · 已锁定':''}<br><span class="muted">${esc(p.note)}</span></li>`).join('')+'</ul>';
  }
  html+='<h3>本阶段产物与证据</h3>';
  html+=s.evidence.length?`<ul class="evidence">${s.evidence.map((e,i)=>`<li><a href="/artifact/${state.revision}/${s.id}/${i}" target="_blank" rel="noopener">${esc(e.description)}</a><small>${esc(e.kind)} · SHA256 ${esc(e.sha256.slice(0,12))}…</small></li>`).join('')}</ul>`:'<p class="muted">尚无已归档产物；完成实际执行后由宿主导入。</p>';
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
}
function render(){
  const state=data.state;$('project-title').textContent=state.project.title;
  $('connection').textContent='本地工程 · 已连接';
  $('revision').innerHTML=[...data.history].reverse().map(h=>`<option value="${h.revision}">版本 ${h.revision}${h.revision===data.current_revision?' · 当前':''}</option>`).join('');$('revision').value=state.revision;
  $('hardware-summary').textContent=data.forms[state.delivery.form].title+(!state.delivery.custom_pcb?'（直接集成）':'');
  $('firmware-summary').textContent=`${state.firmware.generate?'生成固件':'不生成固件'} / ${state.firmware.reference?'参考源码':'无参考源码'} / ${{forbidden:'只读',allowed:'允许修改',not_applicable:'不适用'}[state.firmware.modification]}`;
  const next=data.stages.find(s=>['awaiting_user','blocked','stale'].includes(s.status))||data.stages.find(s=>s.status==='pending');
  $('next-action').textContent=next?next.title+' · '+labels[next.status]:'当前记录已完成';
  $('history-list').innerHTML=[...data.history].reverse().map(h=>`<div class="history-row"><button data-revision="${h.revision}" type="button">v${h.revision}</button><p>${esc(h.event.note)}${h.event.affected?.length?'<br><span class="muted">待复核：'+h.event.affected.map(title).map(esc).join('、')+'</span>':''}</p><small>${esc(new Date(h.created_at).toLocaleString('zh-CN',{hour12:false}))}</small></div>`).join('');
  for(const button of document.querySelectorAll('[data-revision]'))button.addEventListener('click',()=>load(Number(button.dataset.revision)));
  renderGraph();renderDetail();
}
async function load(revision){
  try{if(edited){$('revision').value=data.state.revision;notice('请先保存当前草稿，或使用“刷新记录”放弃草稿。');return;}data=await request('/api/state'+(revision?'?revision='+revision:''));render();if(revision&&revision!==data.current_revision)notice('正在查看历史版本，修改请切换到当前版本。');}
  catch(error){$('connection').textContent='连接中断';notice(error.message,true);}
}
$('edit-form').addEventListener('input',()=>{edited=true;$('impact').textContent='草稿已修改，保存前可预览复核影响。';});
$('hardware-form').addEventListener('change',()=>{if($('hardware-form').value!=='development_board')$('custom-pcb').checked=true;});
$('reference').addEventListener('change',()=>{$('modification').value=$('reference').checked?'forbidden':'not_applicable';});
$('preview').addEventListener('click',async()=>{
  try{const result=await request('/api/preview',formValue());$('impact').textContent=result.affected.length?'需复核：'+result.affected.map(title).join('、')+'。现有文件保留，尚未执行修改。':'仅记录说明，不使现有技术证据失效。';$('form-error').textContent='';}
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
  try{const latest=await request('/api/state');if(latest.current_revision!==data.current_revision){data=latest;render();notice('工程记录已更新。');}$('connection').textContent='本地工程 · 已连接';}
  catch{$('connection').textContent='连接中断 · 请启动本地服务';}
},5000);
load();
