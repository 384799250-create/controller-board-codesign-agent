const $=id=>document.getElementById(id);
const add=(parent,tag,text="")=>{
  const e=document.createElement(tag); e.textContent=text; parent.appendChild(e); return e;
};
const marks=study.cases.filter(c=>c.flags.length);
$("tool").textContent="PCB2 / "+study.pcb+"  ·  ngspice "+study.tool;
$("subtitle").textContent=study.detail;
$("count").textContent=study.cases.length+" 个工况 · "+marks.length+" 个需复核";
for(const [id,key] of [["steps","measurements"],["assumptions","assumptions"],["refs","references"]]){
  study.notes[key].forEach(t=>add($(id),id==="refs"?"p":"li",t));
}
function table(titles,rows) {
  const tbl=add($("parts"),"table");
  const head=add(tbl,"tr"); titles.forEach(t=>add(head,"th",t));
  for (const row of rows){const tr=add(tbl,"tr");row.forEach(t=>add(tr,"td",t));}
}
table(["网络","端点"],Object.entries(study.nets).map(([k,v])=>[k,v.join(" · ")]));
table(["位号","型号","立创编号","标称值"],Object.entries(study.parts).map(([k,p])=>[k,p.mpn,p.lcsc,p.value?p.value+" ±"+p.tolerance_pct+"%":"—"]));
for (const [k,v] of [["原生板",study.native],["分析",study.key]]) add(add($("parts"),"p",k+" SHA256："),"code",v);
const cvs=$("wave"),ctx=cvs.getContext("2d");
const colors=["#69d6af","#ffbc76","#9bc4ff"];
let active,zoom,pointer,start,end,scale;
function pick(i){
  active=study.cases[i];zoom=false;pointer=null;
  $("name").textContent=active.title;
  $("group").textContent=(active.group==="stress"?"压力工况":"筛查工况")+" · "+active.points.length+" 点";
  $("condition").textContent=active.condition;
  $("flag").textContent=active.flags.length?active.flags.join("；"):"在这组假设下，所查指标未超限";
  $("flag").classList.toggle("alert",active.flags.length>0);
  $("measures").replaceChildren();
  for(const [k,v] of active.values){const item=add($("measures"),"div");add(item,"small",k);add(item,"strong",v);}
  for(const [id,f] of [["cir","case.cir"],["log","run.log"],["dat","curve.dat.gz"]])$(id).href=active.id+"/"+f;
  $("choose").selectedIndex=i;
  $("thresholds").textContent=active.kind==="bus"?"虚线：30% / 70% VDD，边沿与脉宽读数基准":active.kind==="rail"?"虚线：板端下限 / 器件下限（仅在图中范围内显示）":"横虚线：稳定后 25% / 75% VDD"+(active.kind==="start"?" · 竖虚线：供电稳定时刻":"");
  [...$("list").children].forEach((el,j)=>el.setAttribute("aria-pressed",j===i));
  $("legend").replaceChildren();
  active.vectors.forEach((v,j)=>{add($("legend"),"span","━ "+v.toUpperCase()).style.color=colors[j];});
  render();
}
function render(){
  const p=active.parameters, pts=active.points, full=pts[pts.length-1][0];
  const w=cvs.clientWidth,h=cvs.clientHeight,ratio=window.devicePixelRatio || 1;
  if(!w||!h)return;
  cvs.width=w*ratio;cvs.height=h*ratio;ctx.scale(ratio,ratio);
  const x0=50,x1=w-23,y0=24,y1=h-34;
  const rail=active.kind==="rail";
  const floor=rail?Math.min(...pts.map(row=>row[2])):0;
  let vmin=rail?Math.floor((floor-0.002)*100)/100:0,vmax=rail?3.31:3.6;
  start=0;end=full;
  const stable=(p.ramp_ms||0)+(p.off_ms||0)+(p.fall_ms||0);
  if(zoom) {
    if(active.kind==="start"){start=Math.max(0,stable-0.3);end=stable+3;}
    if(active.kind==="reset")end=p.pulse_us/1000+0.55;
    if(active.kind==="bus"){start=4.8;end=7.8;}
    if(rail){start=1.8;end=4;}
  }
  $("whole").setAttribute("aria-pressed",!zoom);$("focus").setAttribute("aria-pressed",zoom);
  const x=t=>x0+(x1-x0)*(t-start)/(end-start),y=v=>y1-(y1-y0)*(v-vmin)/(vmax-vmin);
  scale=u=>Math.max(start,Math.min(end,start+(end-start)*(u-x0)/(x1-x0)));
  const line=(a,b,c,d,col,weight=1)=>{
    ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,d);ctx.strokeStyle=col;ctx.lineWidth=weight;ctx.stroke();
  };
  ctx.font="12px Consolas, monospace";ctx.fillStyle="#bad0ca";
  const ticks=w>500?6:3;
  for(let i=0;i<=ticks;i++){
    const t=start+(end-start)*i/ticks;
    line(x(t),y0,x(t),y1,"#33504f");
    ctx.textAlign="center";ctx.fillText(String(+t.toFixed(2)),x(t),y1+18);
  }
  for(let i=0;i<=4;i++){
    const v=vmin+(vmax-vmin)*i/4;
    line(x0,y(v),x1,y(v),"#33504f");
    ctx.textAlign="right";ctx.fillText(v.toFixed(rail?3:2),x0-7,y(v)+4);
  }
  ctx.fillText("V",x0-7,14);ctx.fillText(active.unit,w-5,h-3);
  ctx.save();ctx.beginPath();ctx.rect(x0,y0,x1-x0,y1-y0);ctx.clip();
  ctx.setLineDash([5,4]);
  const refs=rail?[3.2,p.device_min_v]:active.kind==="bus"?[.3*p.vdd_v,.7*p.vdd_v]:[.25*p.vdd_v,.75*p.vdd_v];
  for(const v of refs)line(x0,y(v),x1,y(v),"#a3b4aa");
  if(stable)line(x(stable),y0,x(stable),y1,"#c0dace");
  ctx.setLineDash([]);
  active.vectors.forEach((v,i)=>{
    ctx.beginPath();ctx.strokeStyle=colors[i];ctx.lineWidth=2;
    pts.forEach(row=>ctx.lineTo(x(row[0]),y(row[i+1])));ctx.stroke();
  });
  const aim=pointer??(zoom?(start+end)/2:stable||(rail?12:active.kind==="bus"?6:.1+p.pulse_us/1000));
  let a=0,b=pts.length-1;
  while(b-a>1){let m=(a+b)>>1;if(pts[m][0]<aim)a=m;else b=m;}
  const row=aim-pts[a][0]<pts[b][0]-aim?pts[a]:pts[b];
  pointer=aim;
  line(x(row[0]),y0,x(row[0]),y1,"#e7f4eb");
  active.vectors.forEach((v,i)=>{ctx.beginPath();ctx.arc(x(row[0]),y(row[i+1]),4,0,Math.PI*2);ctx.fillStyle=colors[i];ctx.fill();});
  ctx.restore();
  $("cursor").textContent=[row[0].toFixed(4)+" "+active.unit,...active.vectors.map((n,i)=>n.toUpperCase()+" "+row[i+1].toFixed(4)+" V")].join("   ·   ");
}
function cursor(e){pointer=scale(e.clientX-cvs.getBoundingClientRect().left);render();}
cvs.addEventListener("pointermove",cursor);
cvs.addEventListener("pointerdown",cursor);
cvs.addEventListener("keydown",e=>{
  if(!["ArrowLeft","ArrowRight"].includes(e.key))return;
  e.preventDefault();pointer=Math.min(end,Math.max(start,(pointer??(start+end)/2)+(e.key==="ArrowLeft"?-1:1)*(end-start)/200));render();
});
$("whole").onclick=()=>{zoom=false;pointer=null;render();};
$("focus").onclick=()=>{zoom=true;pointer=null;render();};
study.cases.forEach((c,i)=>{
  const btn=add($("list"),"button");btn.className="case"+(c.flags.length?" alert":"");
  add(btn,"span",String(i+1).padStart(2,"0"));btn.append(c.title);add(btn,"i");
  btn.setAttribute("aria-label",c.title+(c.flags.length?"，需复核":""));
  btn.onclick=()=>pick(i); add($("choose"),"option",c.title+(c.flags.length?" · 需复核":""));
});
$("choose").onchange=e=>pick(e.target.selectedIndex);
pick(Math.max(0,study.cases.indexOf(marks[0])));
new ResizeObserver(render).observe(cvs);
