const t=await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbId);await eda.dmt_EditorControl.waitForDocumentReady(t);
const positions={C1:[180,630],C2:[400,580],R1:[400,510],C3:[400,430],R2:[1580,30],U1:[1000,-150]};const changed=[];
for(const a of await eda.pcb_PrimitiveAttribute.getAll())if(a.getState_Key()==='Designator'&&positions[a.getState_Value()]){const [x,y]=positions[a.getState_Value()];await eda.pcb_PrimitiveAttribute.modify(a.getState_PrimitiveId(),{x,y,rotation:0,fontSize:40,lineWidth:5,alignMode:5});changed.push(a.getState_Value());}
await eda.pcb_Document.save();return {changed,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
