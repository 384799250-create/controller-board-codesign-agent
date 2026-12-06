const tab=await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbId);
if(!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('PCB not ready');
const components=await eda.pcb_PrimitiveComponent.getAll();const read=[];
for(const c of components){const pads=await c.getAllPins();read.push({id:c.getState_PrimitiveId(),designator:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),pads:pads.map(p=>({id:p.getState_PrimitiveId(),number:p.getState_PadNumber(),net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y(),rotation:p.getState_Rotation(),layer:p.getState_Layer(),pad:p.getState_Pad(),hole:p.getState_Hole()}))});}
return {components:read,rules:await eda.pcb_Drc.getCurrentRuleConfiguration(),stackup:await eda.pcb_Layer.getStackup(),layers:await eda.pcb_Layer.getAllLayers(),fonts:[...new Set((await eda.pcb_PrimitiveString.getAll()).map(s=>s.getState_FontFamily()))]};
