const tab=await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbId);if(!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('Not ready');
const pours=await eda.pcb_PrimitivePour.getAll();const centers=pours.map(p=>({id:p.getState_PrimitiveId(),center:p.getState_ComplexPolygon().getCenter(),source:p.getState_ComplexPolygon().getSource()}));
const rebuilt=await eda.pcb_PrimitivePour.rebuildAllCopperRegions();const saved=await eda.pcb_Document.save();
return {centers,rebuilt:rebuilt.length,saved,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
