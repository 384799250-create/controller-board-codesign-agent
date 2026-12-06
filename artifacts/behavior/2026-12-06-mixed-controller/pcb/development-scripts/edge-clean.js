const tab=await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbId);if(!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('PCB not ready');
const removed=[];for(const l of await eda.pcb_PrimitiveLine.getAll())if(l.getState_Net()==='VDD33' && Math.max(l.getState_StartY(),l.getState_EndY())>675.01){removed.push(l.getState_PrimitiveId());await eda.pcb_PrimitiveLine.delete(l.getState_PrimitiveId());}
await eda.pcb_PrimitivePour.rebuildAllCopperRegions();await eda.pcb_Document.save();return {removed,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
