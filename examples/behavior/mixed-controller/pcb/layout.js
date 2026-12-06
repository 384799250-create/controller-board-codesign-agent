const a=__CLI__.args,p=a.plan;
const tab=await eda.dmt_EditorControl.openDocument(a.pcbId);
if(!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('PCB not ready');
await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
const read=[],by={};
for(const c of await eda.pcb_PrimitiveComponent.getAll()){
 const name=c.getState_Designator(),loc=p.placements[name];if(!loc)throw new Error('Unexpected component '+name);
 const moved=await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(),{x:loc[0],y:loc[1],rotation:loc[2]});
 if(!moved)throw new Error('Move failed '+name);
 const pads=await moved.getAllPins();by[name]=Object.fromEntries(pads.map(v=>[v.getState_PadNumber(),{x:v.getState_X(),y:v.getState_Y(),net:v.getState_Net()}]));
 read.push({designator:name,id:moved.getState_PrimitiveId(),x:moved.getState_X(),y:moved.getState_Y(),rotation:loc[2],pads:pads.map(v=>({id:v.getState_PrimitiveId(),number:v.getState_PadNumber(),x:v.getState_X(),y:v.getState_Y(),net:v.getState_Net(),pad:v.getState_Pad(),layer:v.getState_Layer(),hole:v.getState_Hole()}))});
}
const rectangle=(x,y,w,h)=>eda.pcb_MathPolygon.createPolygon([x,y,'L',x+w,y,x+w,y+h,x,y+h,x,y]);
const b=p.outline;const shape=rectangle(b.x,b.y,b.width,b.height);
const outline=await eda.pcb_PrimitivePolyline.create('',11,shape,4,false);if(!outline)throw new Error('Outline failed');
const routes=[];async function route(net,points,width=10,layer=1){
 for(let i=1;i<points.length;i++){const s=points[i-1],e=points[i];if(Math.hypot(s[0]-e[0],s[1]-e[1])<0.001)continue;
 const line=await eda.pcb_PrimitiveLine.create(net,layer,s[0],s[1],e[0],e[1],width,false);if(!line)throw new Error('Route failed');routes.push({id:line.getState_PrimitiveId(),net,layer,points:[s,e],width});}}
const xy=v=>[v.x,v.y];
// Local power distribution and reset RC are placed before general routing.
await route('VDD33',[xy(by.C1['1']),[by.C1['1'].x,675],[600,675],[600,by.U1['2'].y],xy(by.U1['2'])],20);
await route('VDD33',[xy(by.C2['1']),[600,by.U1['2'].y]],20);
await route('VDD33',[xy(by.C1['1']),[by.C1['1'].x,by.R1['1'].y],xy(by.R1['1'])],20);
await route('EN',[xy(by.C3['1']),[600,by.C3['1'].y],[600,by.U1['3'].y],xy(by.U1['3'])],10);
await route('EN',[xy(by.R1['2']),[600,by.R1['2'].y]],10);
const vias=[];async function via(x,y){const v=await eda.pcb_PrimitiveVia.create('GND',x,y,p.via_hole,p.via_diameter);if(!v)throw new Error('Via failed');vias.push({id:v.getState_PrimitiveId(),x,y,net:'GND'});}
for(const [component,x,y] of [['C1',480,640],['C2',480,600],['C3',480,470],['U1',700,675]]){
 const pad=by[component][component==='U1'?'1':'2'];await via(x,y);await route('GND',[xy(pad),[x,y]],20);
}
await via(1295,675);await route('GND',[xy(by.U1['40']),[1295,675]],20);
for(const x of [858.26,913.38,968.50,1023.62])for(const y of [263.575,318.695,373.815,428.935])await via(x,y);
for(const c of ['R3','R4','R5','R6']){const v=by[c]['2'];await via(v.x,-600);await route('GND',[xy(v),[v.x,-600]],15);}
for(const x of [60,1940])for(const y of [-1040,-600,-200,200,600])await via(x,y);
for(const x of [300,700,1100,1500,1800])await via(x,-1040);
const pours=[];
for(const layer of [1,2]){const polygon=rectangle(20,-1080,1960,1760);
 const pour=await eda.pcb_PrimitivePour.create('GND',layer,polygon,'solid',false,'GND_'+layer,1,0,false);pours.push(pour.getState_PrimitiveId());}
const copper=await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
if(!copper.length)throw new Error('No ground copper generated');
if(!(await eda.pcb_Document.save()))throw new Error('Layout save failed');
return {outline:outline.getState_PrimitiveId(),placements:read,criticalRoutes:routes,vias,pours,pouredRegions:copper.length,stackup:await eda.pcb_Layer.getStackup(),rules:await eda.pcb_Drc.getCurrentRuleConfiguration(),drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
