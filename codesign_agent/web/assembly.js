'use strict';
const $=id=>document.getElementById(id);
const rev=Number(document.body.dataset.revision);
const layers={top:['顶铜','#b39251'],silk:['丝印','#e4edde'],mask:['阻焊开窗','#4fd8de'],
  pad:['名义焊盘','#efc371'],paste:['钢网','#dcc6f8'],extra:['超出','#ff6f45'],pin:['1 脚','#ffcd38']};
const visible=new Set(Object.keys(layers));
const color=id=>layers[id][1];
const format=(v,d=4)=>String(Number(v.toFixed(d)));
const pair=xy=>xy.map(v=>format(v,6)).join(', ');
const esc=value=>String(value).replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
let report, selected, panel=false, win, drag=null, didMove=false;
const shift=()=>panel?report.frame.translation_mm:[0,0];
const moved=xy=>xy.map((v,i)=>v+shift()[i]);
const part=()=>report.parts[selected.ref];
const index=new Map();
const info=(id,rows)=>{$(id).innerHTML=rows.map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>').join('');};
const path=(d,fill,stroke='none',w=0,alpha=1)=>!d?'':'<path d="'+esc(d)+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width="'+w+'" opacity="'+alpha+'" fill-rule="evenodd"/>';
const circle=(x,y,r,fill,stroke='none',w=0)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width="'+w+'"/>';
function padArt(p,big){
  const outside=$('outside').value,a=p.paste,[x,y]=p.xy_mm;
  let svg='';
  if(visible.has('pad'))svg+=path(p.nominal_path,'#d7ad64',color('pad'),big?.008:.03,.87);
  if(visible.has('paste')&&a)svg+=path(a.path,color('paste'),'#f7edff',big?.008:.026,.85);
  if(visible.has('mask'))svg+=path(p.mask_path,'none',color('mask'),big?.01:.039);
  if(visible.has('extra')&&a)svg+=path(a.outside_paths[outside],color('extra'),'#ff6f45',big?.004:.04);
  if(!big&&visible.has('pin')&&p.number==='1'){
    svg+=p.paste?circle(x,y,.19,color('pin'),'#372400',.045):circle(x,y,.72,'none',color('pin'),.125);
  }
  if(big&&visible.has('pad'))svg+=path(p.nominal_path,'none',color('pad'),.01);
  return svg;
}
function art(big){
  const a=report.artwork;
  let result='';
  if(visible.has('top'))result+=path(a.top,color('top'),'none',0,.59);
  if(visible.has('silk'))result+=path(a.silk,color('silk'),'none',0,.90);
  for(const p of report.pads)result+=padArt(p,big);
  result+=a.holes_mm.map(([x,y,d])=>circle(x,y,d/2,'#0c1916','#a9894e',.035)).join('');
  if(!big&&$('delta').getAttribute('aria-pressed')==='true'){
    const layer=report.comparison.copper['.GTL'];
    result+=path(layer.removed,'#ff93b9','#ff93b9',.015)+path(layer.added,'#75ffc2','#75ffc2',.015);
  }
  return result;
}
function boardMap(){
  const f=report.frame,[dx,dy]=shift(),[left,low,right,high]=f.bounds_mm;
  let html='<g transform="scale(1 -1)">';
  if(panel){
    html+=path(f.outline_path,'#305046','#91aca0',.1);
    html+=f.tooling_holes_mm.map(([x,y])=>circle(x,y,1,'#0c1916','#a9894e',.07)).join('');
    html+=f.fiducials_mm.map(([x,y])=>circle(x,y,1,'#162921',color('mask'),.06)+circle(x,y,.5,color('pad'))).join('');
  }
  html+='<g transform="translate('+dx+' '+dy+')"><rect x="'+left+'" y="'+low+'" width="'+(right-left)+
    '" height="'+(high-low)+'" fill="#204839" stroke="#90b299" stroke-width=".08"/>'+art(false);
  for(const p of Object.values(report.parts)){
    const [x,y]=p.origin_mm,[a,b]=p.pin1_mm;
    const on=p.ref===selected.ref;
    const size=f.panel?1.12:.64;
    if(on&&visible.has('pin')){
      html+='<path d="M'+x+' '+y+' L'+a+' '+b+'" fill="none" stroke="#ffdb72" stroke-width=".08" stroke-dasharray=".22 .14"/>';
      html+=circle(x,y,.12,'#fff');
    }
    const offset=p.group==='tht'?-1.65:p.ref==='U1'?1.2:0;
    html+='<text x="'+x+'" y="'+(-y+offset)+'" text-anchor="middle" dominant-baseline="central" transform="scale(1 -1)" fill="'+
      (on?'#fff39c':'white')+'" stroke="#123127" paint-order="stroke" stroke-width="'+size*.28+'" font-size="'+size+
      '" font-weight="650" font-family="Consolas,monospace" data-ref="'+esc(p.ref)+'">'+esc(p.ref)+'</text>';
  }
  for(const p of report.pads){
    if(p.uid===selected.uid)html+=path(p.mask_path,'none','#fff58a',.128);
    html+='<g data-pad="'+esc(p.label)+'"><title>'+esc(p.label+' · '+(p.net||'无网'))+'</title>'+
      path(p.mask_path,'transparent')+'</g>';
  }
  $('map').innerHTML=html+'</g></g>';
}
function showWindow(){ $('map').setAttribute('viewBox',win.join(' ')); }
function fit(){
  const f=report.frame,[l,b,r,t]=panel?[0,0,...f.panel_mm]:f.bounds_mm;
  const w=r-l,h=t-b;
  const drawing=$('map').getBBox();
  const top=Math.max(t,-drawing.y),bottom=Math.min(b,-drawing.y-drawing.height);
  const x0=Math.min(l,drawing.x),x1=Math.max(r,drawing.x+drawing.width);
  win=[x0-w*.065,-top-h*.066,x1-x0+w*.13,top-bottom+h*.16];
  $('dims').textContent=format(w)+' × '+format(h)+' mm · 顶视';
  showWindow();
}
function zoom(scale,anchor){
  const [x,y,w,h]=win;
  const [px,py]=anchor||[x+w/2,y+h/2];
  if(w*scale<1.6||w*scale>175)return;
  win=[px+(x-px)*scale,py+(y-py)*scale,w*scale,h*scale];showWindow();
}
function locate(){
  const [x,y]=moved(selected.xy_mm);
  win=[x-3.8,-y-3.8,7.6,7.6];showWindow();
}
function loupe(){
  const p=selected,[x,y]=p.xy_mm;
  const xy=p.mask_path.match(/-?[\d.]+,-?[\d.]+/g).map(s=>s.split(',').map(Number));
  const size=Math.max(...xy.map(([a,b])=>Math.max(Math.abs(x-a),Math.abs(y-b))))*1.38;
  $('closeup').setAttribute('viewBox',[x-size,-y-size,size*2,size*2].join(' '));
  const h=size*.86,l=size*.1;
  let marks='';
  for(const a of [-1,1])for(const b of [-1,1]){
    marks+='M'+(x+a*(h-l))+' '+(y+b*h)+' h'+(a*l)+' v'+(-b*l);
  }
  $('closeup').innerHTML='<g transform="scale(1 -1)">'+art(true)+path(marks,'none','#fff58a',size*.014)+'</g>';
  const outside=$('outside').value,a=p.paste;
  $('flag').textContent=a?(p.flags.includes(outside)?'超出 '+format(a.outside_mm2[outside],6)+' mm²':'未见明显超出'):'通孔 · 无钢网';
  $('flag').classList.toggle('warn',p.flags.includes(outside));
  $('outside').disabled=!a;
}
function detail(){
  const c=part(),p=selected,a=p.paste;
  $('ident').textContent=p.ref+' · '+c.lcsc;
  $('model').textContent=c.mpn+(c.value?' / '+c.value:'');
  $('pad').innerHTML=report.pads.filter(q=>q.ref===p.ref).sort((a,b)=>a.label.localeCompare(b.label,'en',{numeric:true}))
   .map(q=>'<option>'+esc(q.label)+'</option>').join('');
  $('pad').value=p.label;
  const origin=panel?c.review_mid_mm:c.origin_mm;
  const rows=[['装配',c.group.toUpperCase()+' · 顶面 '+c.rotation+'°'],['器件中心 mm',pair(origin)],
    ['1 脚 mm',pair(moved(c.pin1_mm))],['所选焊盘',p.label+' · '+(p.net||'无网')],['焊盘位置 mm',pair(moved(p.xy_mm))],
    ['钢网开口',a?format(a.area_mm2,6)+' mm²':'无'],['丝印间距',format(p.silk_gap_mm,6)+' mm']];
  info('detail',rows);
  const more=[['制造商',c.manufacturer],['封装',c.footprint],['原生 BOM 行',c.bom_row],
    ['实体 / 逻辑脚',c.physical_pads+' / '+c.pin_numbers],['1 脚网络',c.pin1_net||'无网'],
    ['单板原点 mm',pair(c.origin_mm)],['送审中心 mm',pair(c.review_mid_mm)],
    ['原生 CPL 1 脚',pair(c.pin1_cpl_mm)],['1 脚误差 mm',pair(c.pin1_error_mm)],
    ['焊盘 UID',p.uid],['IPC 行',p.ipc_line],['飞针行',p.probe_rows.join(' / ')||'未列出']];
  if(a)more.push(['钢网来源',a.source],['轮廓偏差 mm',format(a.contour_delta_mm,9)],
    ['超名义焊盘 mm²',format(a.outside_mm2.pad,7)],['超实际顶铜 mm²',format(a.outside_mm2.copper,7)],
    ['超阻焊 mm²',format(a.outside_mm2.mask,7)]);
  info('more',more);
  loupe();
  boardMap();
}
function choose(label,auto=true){
  selected=index.get(label);
  if(!selected)throw Error('找不到这个实体焊盘');
  if(auto){
    $('outside').value=selected.flags.includes('mask')?'mask':selected.flags.includes('copper')?'copper':'mask';
    const [x,y]=moved(selected.xy_mm);
    if(win&&(x<win[0]||x>win[0]+win[2]||-y<win[1]||-y>win[1]+win[3]))fit();
  }
  for(const node of $('parts').querySelectorAll('button')){
    const hit=node.dataset.ref===selected.ref;
    node.setAttribute('aria-pressed',String(hit));
    if(hit&&!node.hidden){
      const parent=$('parts');
      if(node.offsetTop<parent.offsetTop+parent.scrollTop||node.offsetTop+node.offsetHeight>parent.offsetTop+parent.scrollTop+parent.offsetHeight)
        parent.scrollTop=node.offsetTop-parent.offsetTop-15;
      if(node.offsetLeft<parent.offsetLeft+parent.scrollLeft||node.offsetLeft+node.offsetWidth>parent.offsetLeft+parent.scrollLeft+parent.offsetWidth)
        parent.scrollLeft=node.offsetLeft-parent.offsetLeft-10;
    }
  }
  for(const node of $('issues').querySelectorAll('button'))node.classList.toggle('current',node.dataset.pad===label);
  detail();
  history.replaceState(null,'','#'+encodeURIComponent(label));
}
function list(){
  const rows=Object.values(report.parts),s=report.stats;
  $('part-count').textContent=rows.length+' 件';
  $('parts').innerHTML=rows.map(c=>{
    const over=report.pads.some(p=>p.ref===c.ref&&p.flags.length);
    return '<button data-ref="'+esc(c.ref)+'" title="'+esc(c.mpn)+'"><b>'+esc(c.ref)+'</b><span>'+esc(c.lcsc)+
      '</span>'+(over?'<i>待审</i>':'<small>'+c.rotation+'°</small>')+'</button>';
  }).join('')+'<p id="empty" hidden>没有匹配的器件</p>';
  $('query').oninput=()=>{
    const query=$('query').value.trim().toLowerCase();
    let count=0;
    for(const node of $('parts').querySelectorAll('button')){
      const c=report.parts[node.dataset.ref];
      node.hidden=![c.ref,c.mpn,c.lcsc,c.footprint,c.value].some(v=>v.toLowerCase().includes(query));
      if(!node.hidden)count++;
    }
    $('empty').hidden=count>0;
  };
  $('parts').onclick=e=>{const el=e.target.closest('button');if(el)choose(el.dataset.ref+'.1');};
  const group=(title,labels,kind)=>!labels.length?'':'<div><strong>'+esc(title)+'</strong>'+[...labels].sort((a,b)=>a.localeCompare(b,'en',{numeric:true}))
   .map(label=>'<button data-type="'+kind+'" data-pad="'+esc(label)+'">'+esc(label)+'</button>').join('')+'</div>';
  $('issues').innerHTML=group('钢网超出阻焊',s.overhangs.mask,'mask')+
    group('仅超铜、未超阻焊',s.overhangs.copper.filter(k=>!s.overhangs.mask.includes(k)),'copper')+
    group('丝印最近 '+format(s.min_silk_gap_mm,6)+' mm',[s.closest_silk_pad],'mask');
  $('issues').onclick=e=>{
    const el=e.target.closest('button');
    if(el){
      $('outside').value=el.dataset.type;$('query').value='';$('query').oninput();
      choose(el.dataset.pad,false);locate();
      $('loupe').scrollIntoView({block:'center'});
    }
  };
}
function configure(){
  const m=$('map');
  $('pad').onchange=()=>choose($('pad').value);
  $('outside').onchange=detail;
  $('frame').hidden=!report.frame.panel;
  $('native').onclick=$('proposal').onclick=e=>{
    panel=e.currentTarget.id==='proposal';
    $('native').setAttribute('aria-pressed',String(!panel));$('proposal').setAttribute('aria-pressed',String(panel));
    detail();fit();
  };
  function delta(active){
    $('delta').setAttribute('aria-pressed',String(active));$('legend').hidden=!active;
    boardMap();
  }
  $('delta').onclick=()=>delta($('legend').hidden);
  $('revision-note').onclick=e=>{
    const button=e.target.closest('button');
    if(!button)return;
    $('query').value='';$('query').oninput();
    choose(button.dataset.pad);delta(true);locate();$('workspace').scrollIntoView({block:'center'});
  };
  $('plus').onclick=()=>zoom(.7);$('minus').onclick=()=>zoom(1/.7);$('fit').onclick=fit;$('focus').onclick=locate;
  $('layers').innerHTML=Object.entries(layers).map(([id,[label]])=>'<label><input type="checkbox" checked value="'+id+'"><i class="'+id+'"></i>'+label+'</label>').join('');
  $('layers').onchange=e=>{visible[e.target.checked?'add':'delete'](e.target.value);detail();};
  function at(e){const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(m.getScreenCTM().inverse());return [p.x,p.y];}
  m.onpointerdown=e=>{
    if(e.button!==0)return;
    drag={win:[...win],x:e.clientX,y:e.clientY,id:e.pointerId};
    didMove=false;
  };
  m.onpointermove=e=>{
    const [x,y]=at(e);
    $('pointer').textContent=pair([x,-y]);
    if(!drag||drag.id!==e.pointerId)return;
    if(!e.buttons){drag=null;return;}
    if(!didMove&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)return;
    didMove=true;m.setPointerCapture(e.pointerId);m.classList.add('drag');
    const scale=m.getScreenCTM().a;
    win[0]=drag.win[0]-(e.clientX-drag.x)/scale;
    win[1]=drag.win[1]-(e.clientY-drag.y)/scale;showWindow();
  };
  m.onpointerup=m.onpointercancel=()=>{drag=null;m.classList.remove('drag');};
  m.onpointerleave=()=>{$('pointer').textContent='';};
  m.onclick=e=>{
    if(didMove)return;
    const el=e.target.closest('[data-pad],[data-ref]');
    if(el)choose(el.dataset.pad||el.dataset.ref+'.1');
  };
  m.addEventListener('wheel',e=>{
    if(!e.ctrlKey&&!e.metaKey)return;
    e.preventDefault();zoom(e.deltaY>0?1.18:.85,at(e));
  },{passive:false});
}
function overview(history){
  const r=report,s=r.stats,f=r.frame;
  const title=f.panel?'N8R8 四路模组底板':'LM75B 温度扩展板';
  document.title=title+' · 嘉立创 EDA 装配复核';
  $('board').textContent=title;
  $('version').textContent=(history?'历史只读 · ':'')+'v'+rev;
  $('subtitle').textContent='嘉立创 EDA 原生工程 · '+s.bom_groups+' 组物料 · '+s.smd+' 贴片 / '+s.tht+' 插件';
  $('metrics').innerHTML=[[s.pads,'实体焊盘'],[s.top_paste,'钢网开口'],[s.overhangs.copper.length,'超出顶铜'],[s.overhangs.mask.length,'超出阻焊']].map(([n,name],i)=>
    '<div class="'+(i>1?'warn':'')+'"><strong>'+n+'</strong>'+name+'</div>').join('');
  $('limits').textContent='钢网与原生封装一致。标色表示超出比较边界，仍需确认印刷、供料角、方向和焊接工艺。图形仅供定位，数值按简化前的制造图层计算。'+
    (f.panel?'载框标出外形、MARK 和定位孔，不显示工艺边铺铜。它是送审 CAM 提案，未做载框 EDA DRC。':'采购的开发板不在本片扩展板的装配范围内。');
  const d=r.comparison, layer=d.copper['.GTL'];
  const jump=pin=>'<button data-pad="'+esc(pin)+'">'+esc(pin)+'</button>';
  const entries=d.changed.map(c=>jump(c.pin)+' 原连 '+jump(c.before)+' → 本版连 '+jump(c.now));
  const caution=d.indistinguishable_silk?'两版丝印相同，需另行区分批次或增加版本标记。':'请核对本版标记。';
  $('revision-note').innerHTML='<p><strong>'+caution+'</strong> 顶铜新增 '+format(layer.added_mm2,6)+
    ' mm²，移除 '+format(layer.removed_mm2,6)+' mm²。</p><div>'+entries.join('</div><div>')+'</div>';
  $('review-count').textContent='原送审稿 · '+r.review.blockers.length+' 项未放行原因';
  $('questions').innerHTML=r.review.blockers.map(b=>'<li>'+esc(b.id+' · '+b.action)+'</li>').join('');
  info('trace',[['原生 PCB',r.basis.pcb_uuid],['原生丝印',d.markings.join(' / ')],['基线',d.baseline],['送审稿',r.review.revision],['单板至送审平移',pair(f.translation_mm)+' mm'],['最大钢网轮廓偏差',format(s.max_paste_error_mm,9)+' mm'],
    ['最大贴片表单轴偏差',format(s.max_cpl_error_mm,7)+' mm'],['最小阻焊间距',format(s.min_mask_web_mm,6)+' mm'],
    ['PCB SHA256',r.basis.source_files_sha256.pcb_native],['送审稿 SHA256',r.review.candidate_sha256],
    ['装配复核 SHA256',r.assembly_sha256]]);
}
async function start(){
  const response=await fetch('/api/assembly/'+rev);
  const data=await response.json();
  if(!response.ok)throw Error(data.error);
  report=data.report;
  if(data.revision!==rev||report.assembly_sha256!==document.body.dataset.identity)throw Error('装配记录与当前版本不一致');
  for(const p of report.pads)index.set(p.label,p);
  document.querySelector('main').hidden=false;
  overview(data.historical);configure();list();
  const hash=decodeURIComponent(location.hash.slice(1));
  choose(index.has(hash)?hash:'R1.1');fit();
}
start().catch(e=>{document.querySelector('main').hidden=true;$('error').hidden=false;$('error').textContent='装配资料读取失败：'+e.message;});
