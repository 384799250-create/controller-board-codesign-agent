// Fresh, checked LM75BD,118 daughterboard only. Positions and paths in mil.
const a = __CLI__.args;
const ok = (v, msg) => { if (!v) throw new Error(msg); return v; };
const info = await eda.dmt_Project.getCurrentProjectInfo();
ok(info.uuid === a.projectId && await eda.dmt_Project.waitForReady(a.path, 5000), 'Not the project copy');
const pcbId = ok(await eda.dmt_Pcb.createPcb(), 'Create PCB');
ok(await eda.dmt_Project.waitForReady(), 'PCB tree');
const board = ok(await eda.dmt_Board.createBoard(a.schematicId, pcbId), 'Associate board');
ok(await eda.dmt_Project.waitForReady(), 'Board tree');
const linked = await eda.dmt_Board.getBoardInfo(board);
ok(linked?.schematic?.uuid === a.schematicId && linked?.pcb?.uuid === pcbId, 'Schematic association');
const tab = await eda.dmt_EditorControl.openDocument(pcbId);
ok(tab && await eda.dmt_EditorControl.waitForDocumentReady(tab), 'PCB not ready');
ok(await eda.pcb_Document.importChanges(a.schematicId, true), 'Import');
await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
const contacts = {}, components = await eda.pcb_PrimitiveComponent.getAll();
ok(components.length === Object.keys(a.placements).length, 'Unexpected component count');
for (const c of components) {
  const ref = c.getState_Designator(), id = c.getState_PrimitiveId();
  const [x,y,rotation] = a.placements[ref];
  const moved = ok(await eda.pcb_PrimitiveComponent.modify(id, {x,y,rotation}), 'Place ' + ref);
  for (const p of await moved.getAllPins()) {
    const key = ref + '.' + p.getState_PadNumber();
    ok(!contacts[key], 'Duplicate contact');
    contacts[key] = [p.getState_X(),p.getState_Y(),p.getState_Net()];
  }
  if (ref === 'J1') {
    const fixed = await eda.pcb_PrimitiveComponent.modify(id,{primitiveLock:true});
    ok(fixed?.getState_PrimitiveLock(), 'J1 placement lock');
  }
}
ok(Object.keys(contacts).length === 18, 'Incomplete contacts');
for (const [net, ends] of Object.entries(a.nets)) {
  for (const end of ends) ok(contacts[end]?.[2] === net, 'Wrong imported net ' + end);
}
const rect = (x,y,w,h) => eda.pcb_MathPolygon.createPolygon([x,y,'L',x+w,y,x+w,y+h,x,y+h,x,y]);
ok(await eda.pcb_PrimitivePolyline.create('',11,rect(0,0,900,850),4,false), 'Board outline');
for (const [net,width,points] of a.tracks) {
  for (let i=1;i<points.length;i++) {
    ok(await eda.pcb_PrimitiveLine.create(net,1,...points[i-1],...points[i],width,false),'Route ' + net);
  }
}
for (const [x,y] of a.vias) ok(await eda.pcb_PrimitiveVia.create('GND',x,y,12,26),'GND via');
for (const layer of [1,2]) {
  ok(await eda.pcb_PrimitivePour.create('GND',layer,rect(16,16,868,818),'solid',false,'GND_'+layer,1,0,false),'GND pour');
}
const designators = [];
for (const attr of await eda.pcb_PrimitiveAttribute.getAll()) {
  const name = attr.getState_Value();
  if (attr.getState_Key() !== 'Designator' || !a.labels[name]) continue;
  const [x,y] = a.labels[name];
  ok(await eda.pcb_PrimitiveAttribute.modify(attr.getState_PrimitiveId(),
    {x,y,rotation:0,fontSize:36,lineWidth:5,alignMode:5}), 'Move label');
  designators.push(name);
}
ok(designators.length === 5, 'Silk designator count');
for (const [x,y,value,size] of a.silk) {
  ok(await eda.pcb_PrimitiveString.create(3,x,y,value,'default',size,5,5,0,false,0,false,false), 'Silk');
}
const fills = await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
ok(fills.length && await eda.pcb_Document.save(), 'Pour or save');
return {pcbId,board,contacts,designators,regions:fills.length,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
