const {outputDir} = __CLI__.args;
const components = await eda.pcb_PrimitiveComponent.getAll();
if (components.length!==2) throw new Error('Expected 2 components');
const pads = {};
for (const component of components) {
  pads[component.getState_Designator()] = Object.fromEntries((await component.getAllPins()).map(p=>[p.getState_PadNumber(),{x:p.getState_X(),y:p.getState_Y(),net:p.getState_Net()}]));
}
const polygon = eda.pcb_MathPolygon.createPolygon(['R',200,200,800,500,0,0]);
if (!polygon) throw new Error('Invalid outline polygon');
const outline = await eda.pcb_PrimitivePolyline.create('',11,polygon,4,false);
if (!outline) throw new Error('Outline creation failed');
const routes=[];
async function route(net,points) {
  for (let i=1;i<points.length;i++) {
    const line=await eda.pcb_PrimitiveLine.create(net,1,points[i-1][0],points[i-1][1],points[i][0],points[i][1],10,false);
    if(!line) throw new Error('Track creation failed');
    routes.push(line.getState_PrimitiveId());
  }
}
const a=pads.R1['2'],b=pads.R2['1'],c=pads.R2['2'],d=pads.R1['1'];
await route('LINK',[[a.x,a.y],[b.x,b.y]]);
await route('RETURN',[[c.x,c.y],[900,c.y],[900,600],[300,600],[300,d.y],[d.x,d.y]]);
if(!(await eda.pcb_Document.save())) throw new Error('PCB save failed');
const drc=await eda.pcb_Drc.checkDetailed({includeGroups:true});
if(drc.failedItems || drc.state!=='passed' || drc.totalCount) throw new Error('PCB DRC failed: '+JSON.stringify(drc));
const gerber=await eda.pcb_ManufactureData.getGerberFile('probe-gerber');
if(!gerber?.size) throw new Error('Empty Gerber');
const path=outputDir+'/probe-gerber.zip';
if(!(await eda.sys_FileSystem.saveFileToFileSystem(path,gerber))) throw new Error('Gerber save failed');
return {outlineId:outline.getState_PrimitiveId(),routes,pads,drc,gerber:{path,sourceName:gerber.name,size:gerber.size}};
