const a=__CLI__.args;
const pcbId=await eda.dmt_Pcb.createPcb();
if(!pcbId)throw new Error('PCB creation failed');
if(!(await eda.dmt_Project.waitForReady()))throw new Error('PCB tree not ready');
const boardName=await eda.dmt_Board.createBoard(a.schematicId,pcbId);
if(!boardName || !(await eda.dmt_Project.waitForReady()))throw new Error('Board association failed');
const board=await eda.dmt_Board.getBoardInfo(boardName);
const info=await eda.dmt_Pcb.getPcbInfo(pcbId);
if(board?.schematic?.uuid!==a.schematicId || board?.pcb?.uuid!==pcbId || info?.parentBoardName!==boardName)
 throw new Error('Explicit Board/schematic/PCB association mismatch');
const tab=await eda.dmt_EditorControl.openDocument(pcbId);
if(!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('PCB document not ready');
if(!(await eda.pcb_Document.importChanges(a.schematicId,true)))throw new Error('Schematic import failed');
const components=await eda.pcb_PrimitiveComponent.getAll();
if(components.length!==13)throw new Error('PCB component count mismatch');
const read=[];
for(const c of components){
 const pads=await c.getAllPins();
 read.push({id:c.getState_PrimitiveId(),designator:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),
  pads:pads.map(p=>({id:p.getState_PrimitiveId(),number:p.getState_PadNumber(),net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y()}))});
}
if(!(await eda.pcb_Document.save()))throw new Error('PCB import save failed');
return {pcbId,boardName,info,board,components:read};
