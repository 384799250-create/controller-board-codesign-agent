'use strict';
const $ = id => document.getElementById(id);
function el(tag, text, cls) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (cls) item.className = cls;
  return item;
}
function button(text, fn) {
  const item = el('button', text);
  item.type = 'button';
  item.addEventListener('click', fn);
  return item;
}
function link(text, href, filename) {
  const item = el('a', text);
  item.href = href;
  if (filename) item.download = filename;
  return item;
}
function svg(tag, attributes, parent, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k,v] of Object.entries(attributes)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}
const mm = n => (n * .0254).toFixed(3);
function drawing(geometry, choose) {
  const map = $('map');
  const [left, bottom, right, top] = geometry.bounds;
  const w = right-left, h = top-bottom;
  const gap = w*.05;
  const base = {x:left-gap, y:-top-gap, w:w+2*gap, h:h+2*gap};
  let view = {...base}, zoom = 1, focus, drag;
  const siteNodes = new Map(), traces = [], captions = [];
  function frame() {
    view.x = Math.min(base.x+base.w-view.w, Math.max(base.x,view.x));
    view.y = Math.min(base.y+base.h-view.h, Math.max(base.y,view.y));
    map.setAttribute('viewBox', [view.x,view.y,view.w,view.h].join(' '));
    map.classList.toggle('magnified', zoom>1);
    $('reset').textContent = Math.round(100*zoom)+'%';
    $('minus').disabled = zoom===1;
    $('plus').disabled = zoom===8;
  }
  function center() {
    view.w = base.w / zoom;
    view.h = base.h / zoom;
    view.x = focus.x-view.w/2;
    view.y = -focus.y-view.h/2;
    frame();
  }
  $('plus').onclick = () => { zoom=Math.min(8,zoom*2); center(); };
  $('minus').onclick = () => { zoom=Math.max(1,zoom/2); center(); };
  $('reset').onclick = () => { zoom=1; center(); };
  $('viewport').addEventListener('keydown', e => {
    const dir = {ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]}[e.key];
    if (!dir || zoom===1) return;
    e.preventDefault();
    view.x+=dir[0]*view.w/5; view.y+=dir[1]*view.h/5;
    frame();
  });
  map.addEventListener('pointerdown', e => {
    if (e.button!==0 || !e.isPrimary) return;
    drag={id:e.pointerId,x:e.clientX,y:e.clientY,vx:view.x,vy:view.y,
          point:e.target.closest('.site')?.dataset.point,moved:false};
    if (zoom>1) map.setPointerCapture(e.pointerId);
  });
  map.addEventListener('pointermove', e => {
    if (drag?.id!==e.pointerId) return;
    const dx=e.clientX-drag.x, dy=e.clientY-drag.y;
    if (Math.hypot(dx,dy)>5) drag.moved=true;
    if (!drag.moved || zoom===1) return;
    map.classList.add('drag');
    const scale=map.getScreenCTM().a;
    view.x=drag.vx-dx/scale; view.y=drag.vy-dy/scale;
    frame();
  });
  function end(e) {
    if (drag?.id!==e.pointerId) return;
    const tap = e.type==='pointerup' && !drag.moved && drag.point;
    drag=null;
    map.classList.remove('drag');
    if (tap) choose(tap);
  }
  for(const name of ['pointerup','pointercancel','lostpointercapture']) map.addEventListener(name,end);
  svg('rect',{x:left,y:-top,width:w,height:h,class:'substrate'},map);
  for (const t of [...geometry.tracks].sort((a,b)=>b.layerId-a.layerId)) {
    const line=svg('line',{x1:t.startX,y1:-t.startY,x2:t.endX,y2:-t.endY,
      'stroke-width':t.width,class:'track'+(t.layerId===2?' bottom':'')},map);
    traces.push([line,t.netName]);
  }
  const headers=new Map();
  for(const p of geometry.points) {
    const group=svg('g',{class:'site '+p.access,'data-point':p.label,
      transform:'translate('+p.x+' '+(-p.y)+') rotate('+(-p.angle)+')'},map);
    svg('title',{},group,p.label+' · '+(p.net||'悬空'));
    const rect={x:-p.width/2,y:-p.height/2,width:p.width,height:p.height};
    if(p.shape!=='RECT')rect.rx=Math.min(p.width,p.height)/2;
    svg('rect',rect,group);
    if(p.drill)svg('circle',{r:p.drill/2,class:'hole'},group);
    svg('circle',{r:Math.max(p.width,p.height)/2+w*.006,class:'ring'},group);
    svg('rect',{x:rect.x-5,y:rect.y-5,width:p.width+10,height:p.height+10,class:'hit'},group);
    siteNodes.set(p,group);
    if(p.access==='header'){
      if(!headers.has(p.ref)) headers.set(p.ref,[]);
      headers.get(p.ref).push(p);
    }
  }

  for(const [ref,pins] of headers) {
    const x=pins.reduce((total,p)=>total+p.x,0)/pins.length, y=-pins[0].y;
    svg('text',{x,y:y-58,class:'mark','font-size':Math.max(28,w*.026)},map,ref);
    for(const p of pins) {
      const label=svg('text',{x:p.x,y:y+78,class:'mark','font-size':Math.max(24,w*.021)},map,p.pin.split('.')[1]);
      captions.push([p,label]);
    }
  }
  // Overlay references relative to the measured pad groups. These are
  // navigation labels, not a reconstruction of the manufactured silkscreen.
  const refs = new Set(geometry.points.filter(p=>p.ref && p.access!=='header').map(p=>p.ref));
  const size=Math.max(26,w*.022);
  for(const ref of refs){
    const members=geometry.points.filter(p=>p.ref===ref);
    const xs=members.map(p=>p.x), ys=members.map(p=>-p.y);
    const xmin=Math.min(...xs), xmax=Math.max(...xs), ymin=Math.min(...ys), ymax=Math.max(...ys);
    let x=(xmin+xmax)/2, y=ymin-size*1.35;
    if(ref==='U1'){
      y=ymax-(ymax-ymin)*(xs.length>8 ? .23 : .46);
      const one=members.find(p=>p.pin==='U1.1');
      svg('circle',{cx:one.x+(xs.length>8?58:-31),cy:-one.y,r:size*.16,class:'pin-one'},map);
    }else if(xmin===xmax && ref==='R2'){
      x=xmin+size*1.8;y=(ymin+ymax)/2;
    }else if(xmin!==xmax){
      x=xmin-size*(ref==='C1'?2.15:1.75);
      if(ref==='R2')x=xmax+size*1.75;
      if(ref==='R1'&&xs.length===2&&w>1500)x=xmin-size*2.35;
      y=(ymin+ymax)/2+size*.3;
      if(ref==='C2'){x=xmin-size*2.35;y+=size*.34;}
      if(ref==='C1' && w<1500){x=(xmin+xmax)/2;y=ymin-size*1.35;}
    }
    const label=svg('text',{x,y,class:'mark ref','font-size':size},map,ref);
    captions.push([{ref},label]);
  }
  $('dims').textContent = Number(mm(w))+' × '+Number(mm(h))+' mm';
  let printZoom;
  window.addEventListener('beforeprint',()=>{printZoom??=zoom;zoom=1;center();});
  window.addEventListener('afterprint',()=>{zoom=printZoom||1;printZoom=undefined;center();});
  frame();
  return p => {
    focus=p;
    for(const [line,net] of traces) line.classList.toggle('match',!!p.net && p.net===net);
    for(const [q,group] of siteNodes) {
      group.classList.toggle('selected',p===q);
      group.classList.toggle('match',q===p || !!p.net && p.net===q.net);
    }
    for(const [q,node] of captions)node.classList.toggle('highlight',q===p || (!q.label && q.ref===p.ref));
    if(zoom>1) center();
  };
}

function show(r, source) {
  const b=r.basis, g=r.geometry, [left,bottom]=g.bounds;
  const kit=!!b.i2c;
  const name=kit?'LM75B 温度扩展板':'N8R8 四路控制底板';
  const address=kit?'0x'+b.i2c.address.toString(16).toUpperCase():'';
  const title=name+' · 实板验收计划';
  document.title=title+' | 嘉立创 EDA';
  $('name').textContent=title;
  $('folio').textContent=name+'  /  PCB2 '+b.pcb_uuid+'  /  计划 '+r.plan_sha256.slice(0,16)+'  /  待实测';
  // Print the board identity in the page margin, outside the step flow.
  if ('CSSMarginRule' in window) {
    const sheet=document.styleSheets[0];
    const label=JSON.stringify($('folio').textContent);
    sheet.insertRule('@page{@top-left{content:'+label+';font:9pt "Microsoft YaHei",sans-serif}}',sheet.cssRules.length);
    $('folio').hidden=true;
  }
  $('count').textContent=r.steps.length+' 项检查';
  $('subtitle').textContent=kit?b.kit+' '+b.revision+'  /  '+address+'  /  '+b.cable_mm+' mm 线束':
    b.parts.U1.mpn+'  /  J2.1～4：'+[1,2,3,4].map(n=>'GPIO'+r.wiring['OUT_'+n].gpio).join('、');
  const src=source.revision;
  if(src) {
    $('origin').textContent=(source.historical?'历史快照':'工程快照')+' v'+src+' · 嘉立创 EDA / PCB2';
    $('back').hidden=false;
    $('back').href='/?revision='+src+'&stage=bench';
  }
  for(const [file,text] of [['points.csv','全部位置 CSV'],['checklist.md','验收单'],['plan.json','计划 JSON'],['sources.zip','复核输入']]){
    $('downloads').append(link(text,src?'/bench/'+src+'/'+file:file,file));
  }
  const a=r.contact_audit;
  $('stats').textContent=a.ipc_pads+' 个焊盘、'+a.ipc_vias+' 个过孔与 IPC-D-356A 接触记录一致。飞针导出 '+a.probe_records+' 条，排针每脚两条。图中 V 编号仅为本版过孔索引。';
  const reviews={matched:'与本版制造审核清单中的 IPC 文件一致，文件核对不代表制造批准。',
    not_listed:'本版制造审核清单未单列单板 IPC，当前仅核对单板导出。',
    no_current_review:'当前没有可关联的制造审核清单。'};
  $('stats').textContent+=' '+(reviews[source.review_ipc]||'独立计划未关联制造审核清单。');
  function pair(dl,k,v){dl.append(el('dt',k),el('dd',v));}
  for(const [k,v] of [['PCB2',b.pcb_uuid],['原生 PCB',b.source_files_sha256.pcb_native],['飞针文件',a.probe_sha256],['IPC 文件',a.ipc_sha256],['BIN',r.firmware?.merged_sha256||'仅硬件'],['计划 SHA256',r.plan_sha256]])pair($('hashes'),k,v);
  const items = new Map(g.points.map(p=>[p.label,p]));
  const opt = $('point'), pads = new Map(), groups=new Map();
  const order={header:'排针',smd:'贴片焊点',covered:'模组底部',floating:'独立空脚',via:'过孔'};
  const names = p => [p.label,p.net||'悬空',p.alias,...(r.wiring[p.net]?.gpio!==undefined?['GPIO'+r.wiring[p.net].gpio]:[])].filter(Boolean).join(' · ');
  for(const [type,label] of Object.entries(order)){
    const list=g.points.filter(p=>p.access===type).sort((a,b)=>a.label.localeCompare(b.label,'en',{numeric:true}));
    if(!list.length)continue;
    const group=el('optgroup');group.label=label+' · '+list.length;
    for(const p of list) {
      group.append(new Option(names(p),p.label));
      if(type==='header'){
        if(!groups.has(p.ref)){
          const div=el('div');div.append(el('b',p.ref));groups.set(p.ref,div);$('quick').append(div);
        }
        const item=button(p.pin.split('.')[1],()=>choose(p.label));
        item.append(el('small',p.net));
        item.setAttribute('aria-label',names(p));
        groups.get(p.ref).append(item);
        pads.set(p.label,item);
      }
    }
    opt.append(group);
  }
  const highlight=drawing(g,choose);
  opt.onchange=()=>choose(opt.value);
  const sections=new Map();
  function openStep(s) {
    const target=sections.get(s.id);
    target.open=true;
    target.querySelector('summary').focus({preventScroll:true});
    target.scrollIntoView({block:'center'});
  }

  function choose(label) {
    const p=items.get(label);
    if(!p)throw new Error('该位置不属于本版 PCB');
    highlight(p);
    for(const [key,item] of pads) item.setAttribute('aria-pressed',String(key===label));
    opt.value=label;
    const info=$('info'), title=el('h3',label), dl=el('dl');
    title.append(el('span',p.net||'悬空 / '+p.alias));
    info.replaceChildren(title);
    const c=r.wiring[p.net];
    if(c){
      const ends=[c.header,c.peer];
      if(c.gpio!==undefined)ends.push('GPIO'+c.gpio);
      if(kit && c.gpio!==undefined)ends.push(address);
      if(c.direction)ends.push(c.direction==='output'?'板端发送':'板端接收');
      info.append(el('p',ends.join('  ·  '),'connect'));
    }
    const part=b.parts[p.ref];
    if(part)pair(dl,'器件',[part.mpn,part.lcsc,part.value].filter(Boolean).join(' / '));
    pair(dl,'距左 / 底',mm(p.x-left)+' / '+mm(p.y-bottom)+' mm');
    pair(dl,'原生 X / Y',p.x+' / '+p.y+' mil');
    pair(dl,'来源',(p.probe.length?'飞针 #'+p.probe.join('、')+' · ':'')+'IPC 第 '+p.ipc+' 行');
    if(p.net)pair(dl,'同网端点',b.nets[p.net].join('、'));
    info.append(dl,el('p',r.access[p.access],'advice'+(p.access==='header'?'':' caution')));
    const direct=r.steps.filter(s=>s.points.includes(label));
    const related=$('related');
    const netSteps=p.net?r.steps.filter(s=>!direct.includes(s)&&s.points.some(a=>items.get(a).net===p.net)):[];
    const relevant=direct.length?direct:netSteps;
    related.replaceChildren(el('p',direct.length?'关联步骤':relevant.length?'同网检查 · 优先使用步骤中的指定点':'无直接测量步骤，核对位置与隔离','minor'));
    for(const s of relevant)related.append(button(s.id+' '+s.title,()=>openStep(s)));
    const hash='#'+encodeURIComponent(p.label);
    if(location.hash!==hash)history.replaceState(null,'',hash);
  }
  for(const s of r.steps) {
    const row=el('details'), summary=el('summary'), body=el('div',undefined,'instruction');
    sections.set(s.id,row);
    const picks=el('div',undefined,'picks');
    picks.append(el('b','定位'));
    for(const p of s.points)picks.append(button(p,()=>{
      choose(p);
      $('viewport').focus({preventScroll:true});
      $('viewport').scrollIntoView({block:'center'});
    }));
    summary.append(el('code',s.id),document.createTextNode(s.title),el('span','待测'));
    body.append(picks);
    for(const [k,v] of [['操作',s.action],['判据',s.expect],['留存',s.record]]){
      const line=el('p');line.append(el('b',k),document.createTextNode(v));body.append(line);
    }
    if(src && source.cases && s.cases.length) {
      const links=el('div',undefined,'case-links');
      links.append(el('b','对照局部仿真'));
      for(const id of s.cases)if(source.cases[id])links.append(link(source.cases[id],'/circuit/'+src+'/#'+encodeURIComponent(id)));
      if(links.children.length>1)body.append(links);
    }
    body.append(el('p','实测及单位 __________________　判定 __________　原始证据编号 ______________','write-in'));
    row.append(summary,body);
    $('steps').append(row);
  }
  const all=[...sections.values()];
  function update(){ $('all').textContent=all.every(e=>e.open)?'收起全部步骤':'展开全部步骤'; }
  for(const d of all)d.addEventListener('toggle',update);
  $('all').onclick=()=>{const open=!all.every(e=>e.open);for(const d of all)d.open=open;update();};
  const sheet=$('paper'), table=el('table'), cols=el('tr');
  sheet.append(el('p','板号 ______　批次 / 返修 ______　实测镜像 ______　仪器 / 校准 ______　日期 / 执行人 ______'));
  for(const heading of ['排针','网络','对应端','GPIO','距板左 / 底 (mm)'])cols.append(el('th',heading));
  table.append(cols);
  for(const label of pads.keys()){
    const p=items.get(label),c=r.wiring[p.net],tr=el('tr');
    const peer=c?.peer||b.nets[p.net].filter(k=>k.startsWith('U1.')).join('、');
    for(const v of [label,p.net,peer,c?.gpio===undefined?'':'GPIO'+c.gpio,mm(p.x-left)+' / '+mm(p.y-bottom)])tr.append(el('td',v));
    table.append(tr);
  }
  sheet.append(table);
  let restore;
  window.addEventListener('beforeprint',()=>{restore??=all.filter(d=>!d.open);for(const d of all)d.open=true;});
  window.addEventListener('afterprint',()=>{for(const d of restore||[])d.open=false;restore=null;});
  $('print').onclick=()=>window.print();
  $('print').disabled=false;
  const initial=location.hash?decodeURIComponent(location.hash.slice(1)):(kit?'J1.3':'J2.1');
  choose(initial);
  $('load').hidden=true;
  $('app').hidden=false;
}
(async function() {
  try {
    const offline=$('snapshot');
    if(offline){show(JSON.parse(offline.textContent),{});return;}
    const {revision,plan}=document.body.dataset;
    const response=await fetch('/api/bench/'+revision);
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||'资料不可用');
    if(data.revision!==Number(revision)||data.report.plan_sha256!==plan)throw new Error('版本已更新，请从工作流重新打开');
    show(data.report,data);
  } catch(e) {
    $('load').hidden=false;
    $('load').textContent='无法显示测点：'+e.message;
  }
})();
