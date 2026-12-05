const {pcbId,schematicId} = __CLI__.args;
const tab = await eda.dmt_EditorControl.openDocument(pcbId);
if (!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab))) throw new Error('PCB not ready');
if (!(await eda.pcb_Document.importChanges(schematicId,true))) throw new Error('Schematic import failed');
const components = await eda.pcb_PrimitiveComponent.getAll();
if (components.length !== 2) throw new Error('Expected 2 PCB components, found '+components.length);
const placed = [];
for (const component of components) {
  const designator = component.getState_Designator();
  const updated = await eda.pcb_PrimitiveComponent.modify(component.getState_PrimitiveId(),{x:designator==='R1'?400:800,y:400,rotation:0});
  if (!updated) throw new Error('PCB placement failed');
  const pads = await updated.getAllPins();
  placed.push({id:updated.getState_PrimitiveId(),designator:updated.getState_Designator(),uniqueId:updated.getState_UniqueId(),x:updated.getState_X(),y:updated.getState_Y(),pads:pads.map(p=>({number:p.getState_PadNumber(),net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y()}))});
}
if (!(await eda.pcb_Document.save())) throw new Error('PCB save returned false');
return {placed,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
