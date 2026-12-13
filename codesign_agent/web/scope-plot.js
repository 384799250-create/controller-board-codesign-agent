// The cursor snaps to actual samples. The shaded interval uses interpolated endpoints.
const $=id=>document.getElementById(id);
const canvas=$('wave'),ctx=canvas.getContext('2d');
const colors={VDD33:'#79dbb5',EN:'#ffbe78',SDA:'#ffbe78',SCL:'#9bc8ff'};
let data,range,cursor,focus,scale,requestId;
const clamp=(v,a,b)=>Math.max(a,Math.min(v,b));
const number=(n,d=5)=>Number(n.toFixed(d)).toString();
function nearest(v) {
  const x=data.times;
  let a=0,b=x.length-1;
  while(b-a>1){
    const m=(a+b)>>1;
    if(x[m]<v)a=m;else b=m;
  }
  return Math.abs(x[a]-v)<Math.abs(x[b]-v)?a:b;
}
function tick(t,unit){
  return number(t*unit[0],4);
}
function redraw(){
  if(!requestId)requestId=requestAnimationFrame(()=>{requestId=0;draw();});
}
function focusRange(pair){
  const times=data.times,first=times[0],last=times.at(-1),span=last-first;
  focus=pair;
  if(pair){
    const width=pair[1]-pair[0],pad=width>0?Math.max(width*.5,4*data.report.sampling.min_step_s):span*.08;
    range=[Math.max(first,pair[0]-pad),Math.min(last,pair[1]+pad)];
    cursor=nearest((pair[0]+pair[1])*.5);
  }else{
    range=[first,last];
    cursor=nearest(data.report.acquisition.stable_s??(first+span*.5));
  }
  $('whole').setAttribute('aria-pressed',String(!pair));
  redraw();
}
function draw(){
  if(!data)return;
  const w=canvas.clientWidth,h=canvas.clientHeight,ratio=devicePixelRatio||1;
  if(!w||!h)return;
  const {times,signals,report}=data;
  const {mode,stable_s:stable}=report.acquisition;
  const [start,end]=range;
  const a=Math.max(0,nearest(start)-1),b=Math.min(times.length-1,nearest(end)+1);
  let min=Infinity,max=-Infinity;
  for(const ys of Object.values(signals)){
    for(let i=a;i<=b;i++){min=Math.min(min,ys[i]);max=Math.max(max,ys[i]);}
  }
  const pad=Math.max(mode==='rail'?.001:.08,(max-min)*.075);
  min-=pad;max+=pad;
  canvas.width=w*ratio;canvas.height=h*ratio;ctx.scale(ratio,ratio);
  const x0=53,x1=w-29,y0=15,y1=h-34;
  const x=t=>x0+(x1-x0)*(t-start)/(end-start),y=v=>y1-(y1-y0)*(v-min)/(max-min);
  scale=u=>start+(end-start)*clamp((u-x0)/(x1-x0),0,1);
  const unit=Math.max(Math.abs(start),Math.abs(end))>=.001?[1e3,'ms']:[1e6,'µs'];
  function line(a,b,c,d,color){
    ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,d);ctx.strokeStyle=color;ctx.lineWidth=1;ctx.stroke();
  }
  ctx.font='12px Consolas, monospace';ctx.fillStyle='#bad0ca';
  const ticks=w>570?6:2;
  for(let i=0;i<=ticks;i++){
    const t=start+(end-start)*i/ticks;
    line(x(t),y0,x(t),y1,'#33504f');
    ctx.textAlign='center';ctx.fillText(tick(t,unit),x(t),y1+18,56);
  }
  for(let i=0;i<=4;i++){
    const v=min+(max-min)*i/4;
    line(x0,y(v),x1,y(v),'#33504f');
    ctx.textAlign='right';ctx.fillText(v.toFixed(mode==='rail'?3:2),x0-7,y(v)+4,43);
  }
  ctx.fillText('V',x0-7,10);ctx.fillText(unit[1],w-6,h-3);
  ctx.save();ctx.beginPath();ctx.rect(x0,y0,x1-x0,y1-y0);ctx.clip();
  if(focus){
    const l=x(focus[0]),r=x(focus[1]);
    ctx.fillStyle='#ffcb7a1f';ctx.fillRect(l,y0,r-l,y1-y0);
    for(const u of [l,r])line(u,y0,u,y1,'#d7ad6a');
  }
  function path(values,k,color,width) {
    ctx.beginPath();
    for(let i=a;i<=b;i++)ctx.lineTo(x(times[i]),y(values[i]*k));
    ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
  }
  ctx.setLineDash([5,4]);
  if(mode==='rail'){
    for(const v of [3.2,3.4])line(x0,y(v),x1,y(v),'#edc890');
  }else{
    for(const k of mode==='bus'?[.3,.7]:[.25,.75])path(signals.VDD33,k,'#92aba5',1);
    if(stable!==null)line(x(stable),y0,x(stable),y1,'#cee4d6');
  }
  ctx.setLineDash([]);
  for(const [net,ys] of Object.entries(signals))path(ys,1,colors[net],2);
  const u=x(times[cursor]);
  line(u,y0,u,y1,'#ebf3ee');
  const readout=['第 '+(cursor+1)+' 点',number(times[cursor]*unit[0],7)+' '+unit[1]];
  for(const [net,ys] of Object.entries(signals)){
    ctx.beginPath();ctx.arc(u,y(ys[cursor]),3.8,0,Math.PI*2);ctx.fillStyle=colors[net];ctx.fill();
    readout.push(net+' '+ys[cursor].toFixed(4)+' V');
  }
  ctx.restore();
  $('cursor').textContent=readout.join('  ·  ');
}
function point(e) {
  if(!data||!scale)return;
  cursor=nearest(scale(e.clientX-canvas.getBoundingClientRect().left));
  redraw();
}
canvas.addEventListener('pointermove',point);canvas.addEventListener('pointerdown',point);
canvas.addEventListener('keydown',e=>{
  if(!data || !['ArrowRight','ArrowLeft'].includes(e.key))return;
  e.preventDefault();
  cursor=clamp(cursor+(e.key==='ArrowRight'?1:-1),nearest(range[0]),nearest(range[1]));
  redraw();
});
new ResizeObserver(redraw).observe(canvas);
export function plot(payload){
  data=payload;
  $('legend').replaceChildren();
  for(const net of Object.keys(data.signals)){
    const item=document.createElement('span');
    item.textContent=net;item.style.color=colors[net];$('legend').append(item);
  }
  function choose(node,pair){
    for(const btn of $('readings').querySelectorAll('button')){
      btn.setAttribute('aria-pressed',String(btn===node));
    }
    focusRange(pair);
  }
  $('whole').onclick=()=>choose(null,null);
  choose(null,null);
  return choose;
}
