import {plot} from './scope-plot.js';
const $=id=>document.getElementById(id);
const rev=Number(location.pathname.split('/')[2]);
const endpoint='/api/scope/'+rev;
const sources={simulation:'仿真回放',fixture:'测试数据',scope:'仪器声明'};
const status={review:'需复核',insufficient:'资料不足',within_window:'窗口内未超限'};
const modes={rail:'工作供电',bus:'总线时序',start:'冷上电',restart:'断电恢复',reset:'外部复位'};
const reasons={
  VDD_BEFORE_STABLE:'稳定前供电曾低于 −0.3 V 或高于 3.4 V',EN_BEFORE_STABLE:'稳定前 EN 曾提前拉高又回落',
  VDD_LOW:'板端供电低于 3.2 V',VDD_HIGH:'板端供电高于 3.4 V',
  INVALID_REFERENCE:'VDD 不能作为有效阈值参考',SAMPLE_GAP:'最大采样间隔过长，请提高采样率或检查丢点',
  TOO_FEW_SAMPLES:'采样点不足',SHORT_RAIL_WINDOW:'供电记录不足 1 µs',
  SHORT_AFTER_STABLE:'稳定后记录过短',START_MISSING:'缺少从低压启动的记录',
  NOT_COLD_START:'初始供电偏高，不能作为冷上电',RESTART_MISSING:'未记录断电前的正常供电',
  OFF_RAIL_CLAMP_UNKNOWN:'断电时钳位与放电路径待核实',EN_EXCURSION:'EN 与电源压差异常，检查残压与回灌',
  EN_EARLY_HIGH:'供电稳定时 EN 已经为高',EN_LOW_WINDOW:'供电稳定后 EN 低电平不足 50 µs',
  EN_HIGH_MISSING:'未见 EN 完整释放至高电平',EN_REPEAT:'EN 出现额外翻转',
  RESET_MISSING:'缺少完整的高→低→高复位过程',RESET_LOW_WINDOW:'未确认至少 50 µs 的有效复位低电平',
  SCL_HIGH:'SCL 高电平不足 4.0 µs',SCL_LOW:'SCL 低电平不足 4.7 µs',
  IMAGE_UNCONFIRMED:'未确认本版固件实际运行',
};
function explain(code){
  if(reasons[code])return reasons[code];
  const i=code.indexOf('_'),net=code.slice(0,i),label=({
    LEVEL:'电平裕量需复核',RISE:'上升时间超过 1000 ns',FALL:'下降时间超过 300 ns',
    EXCURSION:'电压可能超出供电范围',MISSING_HIGH:'没有完整高脉冲',MISSING_LOW:'没有完整低脉冲',
    MISSING_RISE:'缺少上升沿',MISSING_FALL:'缺少下降沿',TRUNCATED:'采样窗口截断了翻转',
    UNDERRESOLVED:'边沿内采样点不足',GLITCH:'检查短脉冲或毛刺',RECROSS:'阈值反复穿越',
  })[code.slice(i+1)];
  return label?net+' '+label:code;
}
function add(parent,tag,text,cls){
  const node=document.createElement(tag);node.textContent=text;
  if(cls)node.className=cls;parent.append(node);return node;
}
function link(parent,label,url,name){
  const node=add(parent,'a',label);node.href=url;
  if(name)node.download=name;
}
function format(n,d=4){return typeof n==='number'?String(Number(n.toFixed(d))):'—';}
async function request(path){
  const reply=await fetch(path);
  const data=await reply.json();
  if(!reply.ok||data.revision!==rev)throw Error(data.error||'记录版本不一致');
  return data;
}
let listing,ticket=0;
function metrics(r,focus){
  const area=$('readings');area.replaceChildren();
  const values=r.metrics,rail=values.VDD33,en=values.EN;
  const item=(label,val,unit,hint,range,code)=>{
    const bad=r.flags.includes(code);
    const part=add(area,range?'button':'div','',bad?'review':'');
    add(part,'small',label);
    add(part,'strong',val===null||val===undefined?'未捕获':format(val,unit==='V'?5:4)+' '+unit);
    add(part,'small',hint);
    if(range){
      part.type='button';part.setAttribute('aria-pressed','false');
      part.onclick=()=>focus(part,range);
    }
  };
  function span(label,reading,unit,limit,code){
    const hint=limit+(reading?' · '+reading.count+' 次':'');
    item(label,reading?.value,unit,hint,reading?[reading.from_s,reading.to_s]:null,code);
  }
  for(const net of ['SCL','SDA']){
    const m=values[net];if(!m)continue;
    if(net==='SCL'){
      span('SCL 最短高电平',m.high_us,'µs','≥ 4.0 µs','SCL_HIGH');
      span('SCL 最短低电平',m.low_us,'µs','≥ 4.7 µs','SCL_LOW');
    }
    span(net+' 最长上升',m.rise_ns,'ns','≤ 1000 ns',net+'_RISE');
    span(net+' 最长下降',m.fall_ns,'ns','≤ 300 ns',net+'_FALL');
    item(net+' 最低电压',m.min_v,'V','窗口极值 · 非带载 VOL',null,net+'_LEVEL');
  }
  if(en){
    if(r.acquisition.mode==='reset'){
      span('最短复位低电平',en.low_us,'µs','≥ 50 µs','RESET_LOW_WINDOW');
      item('EN 最低电压',en.min_en_v,'V','复位窗口');
    }else{
      item('稳定后保证低',en.guaranteed_low_us,'µs','≥ 50 µs',
        en.low_end_s!=null?[en.stable_s,en.low_end_s]:null,'EN_LOW_WINDOW');
      item('稳定瞬间 EN',en.en_at_stable_v,'V','t = '+format(en.stable_s*1000)+' ms',
        [en.stable_s,en.stable_s],'EN_EARLY_HIGH');
      item('最大 EN − VDD',en.max_en_above_supply_v,'V','含稳定前时段',null,'EN_EXCURSION');
    }
    if(en.high_at_stable){
      const high=add(area,'div','','review');
      add(high,'small','EN 释放');add(high,'strong','稳定时已高');add(high,'small','无稳定后的释放沿');
    }else{
      item('有效低区后释放',en.high_at_s==null?null:en.high_at_s*1000,'ms','时间轴绝对时刻',
        en.high_at_s!=null?[en.high_at_s,en.high_at_s]:null);
    }
  }
  const qualifier=r.acquisition.stable_s===null?'':'稳定后';
  item(qualifier+'供电最低',rail.min_v,'V','≥ 3.2 V',[rail.min_at_s,rail.min_at_s],'VDD_LOW');
  item(qualifier+'供电最高',rail.max_v,'V','≤ 3.4 V',[rail.max_at_s,rail.max_at_s],'VDD_HIGH');
  if(r.acquisition.mode==='rail'){
    item('供电峰峰值',rail.peak_to_peak_mv,'mV','最高值 − 最低值');
    item('供电跌落',rail.drop_from_first_mv,'mV','首点 − 最低值');
  }
}
function show(payload,item){
  const r=payload.report,m=r.acquisition,b=r.board,s=r.sampling;
  if(r.capture_sha256!==item.capture_sha256||b.plan_sha256!==listing.board.plan_sha256)
    throw Error('测点计划或波形版本已更新，请重新打开');
  $('name').textContent=m.conditions;
  $('tag').textContent=[sources[m.source],m.step+' '+modes[m.mode],s.samples.toLocaleString('zh-CN')+' 点',
    m.origin.serial||null].filter(Boolean).join('  ·  ');
  $('verdict').textContent=status[r.screening];$('verdict').className=r.screening;
  const findings=$('findings');findings.replaceChildren();
  if(r.flags.length)add(findings,'p',r.flags.map(explain).join('；')+'。','review');
  if(r.issues.length)add(findings,'p','需补证：'+r.issues.map(explain).join('；')+'。','insufficient');
  if(!r.flags.length&&!r.issues.length)add(findings,'p','所查区间无超限记录，其他项目仍须单独验证。');
  const pins=$('pins');pins.replaceChildren();
  const loc=x=>'/bench/'+rev+'/#'+encodeURIComponent(x.label);
  for(const [net,p] of Object.entries(r.sites.signals)){
    link(pins,net+' '+p.label,loc(p));
  }
  link(pins,'参考地 '+m.ground,loc(r.sites.reference));
  $('thresholds').textContent=m.mode==='rail'?'虚线：3.2 / 3.4 V（范围内显示）':m.mode==='bus'?
    '虚线：30% / 70% VDD':'虚线：25% / 75% VDD'+(m.stable_s==null?'':' · 竖线为供电稳定时刻');
  const res=m.mode==='rail'||m.mode==='bus'?[1e9,' ns']:[1e6,' µs'];
  $('detail').textContent='最大间隔 '+format(s.max_step_s*res[0])+' / 要求 ≤ '+format(s.required_max_step_s*res[0])+res[1];
  const facts=$('facts');facts.replaceChildren();
  function pair(k,v){if(v!=null){add(facts,'dt',k);add(facts,'dd',v);}}
  const step=listing.steps.find(x=>x.id===m.step);
  pair(step.id+' 判据',step.expect);
  pair('来源说明',m.source==='scope'?'仪器来源与接线为提交者声明，需人工核实。':
    '用于核对处理算法。测点为网络映射，没有实物接线。');
  pair('稳定依据',m.stable_basis);
  const fields={case:'工况',serial:'样板编号',captured_at:'采集时间',instrument:'仪器',probe:'探头',operator:'执行人',
                calibration:'校准记录',running_image:'运行固件',study_sha256:'仿真报告',trace_sha256:'原始波形'};
  for(const [k,v] of Object.entries(m.origin))pair(fields[k],v);
  for(const p of [...Object.values(r.sites.signals),r.sites.reference]){
    pair(p.channel||'参考地',p.net+' · '+p.label+' · IPC 第 '+p.ipc+' 行 · 焊盘 '+p.uid);
  }
  pair('PCB2',b.pcb_uuid);pair('原生板文件',b.pcb_sha256);pair('测点计划',b.plan_sha256);
  pair('计划固件',b.merged_sha256||'仅硬件');pair('原始 CSV',r.files_sha256['trace.csv']);pair('记录',r.capture_sha256);
  $('more').open=false;
  const links=$('links');links.replaceChildren();
  for(const [name,text] of [['trace.csv',m.source==='simulation'?'回放 CSV':'原始 CSV'],['scope.json','分析记录'],['capture.zip','完整记录包']]){
    link(links,text,r.capture_sha256+'/'+name,m.step+'-'+r.capture_sha256.slice(0,10)+'-'+name);
  }
  if(m.source==='simulation')link(links,'对照仿真工况','/circuit/'+rev+'/#'+encodeURIComponent(m.origin.case));
  $('content').hidden=false;
  metrics(r,plot(payload));
}
async function select(item){
  const token=++ticket;
  $('content').hidden=true;$('busy').hidden=false;
  for(const btn of $('list').children)btn.setAttribute('aria-pressed',String(btn.dataset.id===item?.capture_sha256));
  if(!item){$('busy').textContent='没有符合筛选条件的记录。';return;}
  $('busy').textContent='正在读取并复核采样点…';
  $('choose').value=item.capture_sha256;
  try{
    const payload=await request(endpoint+'/'+item.capture_sha256);
    if(token!==ticket)return;
    show(payload,item);
    history.replaceState(null,'','#'+item.capture_sha256);
    $('busy').hidden=true;
  }catch(error){
    if(token===ticket){$('busy').textContent=error.message;$('content').hidden=true;}
  }
}
function filter(first=false){
  const items=listing.items.filter(x=>(!$('step').value||x.step===$('step').value)&&
    (!$('source').value||x.source===$('source').value)&&
    (!$('filter').value||x.screening===$('filter').value));
  $('list').replaceChildren();$('choose').replaceChildren();
  for(const item of items){
    const button=add($('list'),'button','');button.type='button';
    button.dataset.id=item.capture_sha256;
    const desc=add(button,'small',item.step+' · '+sources[item.source]);
    add(desc,'span',status[item.screening],item.screening);
    const title=(item.serial?item.serial+' · ':'')+item.title;
    add(button,'strong',title);button.title='v'+item.revision+' · '+title;
    button.onclick=()=>select(item);
    const opt=add($('choose'),'option',item.step+' · '+title+' · '+status[item.screening]);
    opt.value=item.capture_sha256;
  }
  $('choose').disabled=!items.length;
  const current=items.find(i=>i.capture_sha256===location.hash.slice(1));
  if(first&&location.hash&&!current)throw Error('本版本没有指定波形');
  select(current||items.find(i=>i.screening==='review')||items[0]);
}
function init(){
  const {board,items,totals,steps}=listing;
  $('rev').textContent=(listing.history?'历史只读':'工程快照')+' v'+rev;
  $('project').textContent=listing.title+'  ·  PCB2 '+board.pcb_uuid;
  $('board').href='/bench/'+rev+'/';$('back').href='/?revision='+rev+'&stage=bench';
  $('summary').textContent='参考 '+totals.reference+' 份 · 仪器声明 '+totals.instrument+' 份 · 需复核 '+totals.review+' 份';
  for(const [id,labels] of [['source',sources],['filter',status]]){
    for(const [k,v] of Object.entries(labels)){
      const n=items.filter(x=>x[id==='source'?'source':'screening']===k).length;
      add($(id),'option',v+' ('+n+')').value=k;
    }
    $(id).onchange=()=>filter();
  }
  for(const step of steps){
    const n=items.filter(x=>x.step===step.id).length;
    if(n)add($('step'),'option',step.id+' · '+step.title+' ('+n+')').value=step.id;
  }
  $('step').onchange=()=>filter();
  $('choose').onchange=e=>select(items.find(i=>i.capture_sha256===e.target.value));
  const measured=items.filter(i=>i.source==='scope');
  $('coverage').textContent=steps.length+' 项计划中，'+new Set(measured.map(x=>x.step)).size+' 项有仪器波形声明。仅统计当前版本的电压记录，其他证据另查。';
  for(const step of steps){
    const rows=measured.filter(i=>i.step===step.id);
    const row=add($('steps'),'p',step.id+'　'+step.title);
    const text=rows.length?rows.length+' 份仪器声明 · '+rows.filter(i=>i.screening!=='within_window').length+' 份待查':'无仪器波形记录';
    add(row,'small',text);
  }
  filter(true);
  $('app').hidden=false;$('load').hidden=true;
}
try{
  listing=await request(endpoint);
  init();
}catch(error){$('load').textContent='暂时无法显示记录：'+error.message;}
