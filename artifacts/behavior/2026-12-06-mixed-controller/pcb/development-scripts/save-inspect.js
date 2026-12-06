const tab=await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbId);if(!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('Not ready');
const saved=await eda.pcb_Document.save();
const pours=await eda.pcb_PrimitivePour.getAll();
return {saved,pours:pours.map(p=>({id:p.getState_PrimitiveId(),net:p.getState_Net(),layer:p.getState_Layer(),source:p.getState_ComplexPolygon().getSource()})),drc:await eda.pcb_Drc.checkDetailed({includeGroups:true}),ratlines:await eda.pcb_Document.getRatlines()};
