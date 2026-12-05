const {identity,pageId,pcbId,outputDir} = __CLI__.args;
function checked(r) {if(!r?.ok)throw new Error(JSON.stringify(r?.error||r));return r.value;}
let tab=await eda.dmt_EditorControl.openDocument(pageId);
if(!tab||!(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('Schematic not ready');
const before=checked(await eda.sch_SourcePrimitiveComponent.get({...identity,designator:'R2'}));
const updated=checked(await eda.sch_SourcePrimitiveComponent.update({...identity,primitiveId:before.primitiveId,designator:'R20'}));
const after=checked(await eda.sch_SourcePrimitiveComponent.get({...identity,designator:'R20'}));
if(after.primitiveId!==before.primitiveId||after.properties['Unique ID']!==before.properties['Unique ID'])throw new Error('Schematic identity changed');
const persist=checked(await eda.sch_SourceDocument.waitForPersistReady({projectId:identity.projectId}));
const consistent=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000});
if(!consistent.ok)throw new Error('Consistency failed');
const schDrc=await eda.sch_Drc.check(true,false,true);
if(schDrc.length)throw new Error('Schematic DRC failed');
for(const [target,file] of [
  ['changed-bom.csv',await eda.sch_ManufactureData.getBomFile('changed-bom','csv')],
  ['changed-netlist.enet',await eda.sch_ManufactureData.getNetlistFile('changed-netlist','JLCEDA')],
  ['changed-schematic.png',await eda.sch_ManufactureData.getPngFile('changed-schematic',{width:1600})]
]){if(!file?.size||!(await eda.sys_FileSystem.saveFileToFileSystem(outputDir+'/'+target,file)))throw new Error('Export failed: '+target);}
tab=await eda.dmt_EditorControl.openDocument(pcbId);
if(!tab||!(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('PCB not ready');
const beforePcb=await eda.pcb_PrimitiveComponent.getAll();
const old=beforePcb.find(c=>c.getState_UniqueId()===before.properties['Unique ID']);
if(!old)throw new Error('Missing associated PCB component');
const previous={id:old.getState_PrimitiveId(),x:old.getState_X(),y:old.getState_Y(),uniqueId:old.getState_UniqueId()};
const beforeTracks=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
if(!(await eda.pcb_Document.importChanges(undefined,true)))throw new Error('PCB ECO import failed');
const pcbComponents=await eda.pcb_PrimitiveComponent.getAll();
const renamed=pcbComponents.find(c=>c.getState_UniqueId()===previous.uniqueId);
if(!renamed||renamed.getState_Designator()!=='R20'||renamed.getState_PrimitiveId()!==previous.id||renamed.getState_X()!==previous.x||renamed.getState_Y()!==previous.y)throw new Error('PCB ECO lost identity or placement');
const afterTracks=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
if(JSON.stringify([...beforeTracks].sort())!==JSON.stringify([...afterTracks].sort()))throw new Error('ECO changed tracks');
if(!(await eda.pcb_Document.save()))throw new Error('PCB save failed');
const pcbDrc=await eda.pcb_Drc.checkDetailed();
if(pcbDrc.state!=='passed'||pcbDrc.failedItems||pcbDrc.totalCount)throw new Error('PCB DRC failed');
const gerber=await eda.pcb_ManufactureData.getGerberFile('changed-gerber');
if(!gerber?.size||!(await eda.sys_FileSystem.saveFileToFileSystem(outputDir+'/changed-gerber.zip',gerber)))throw new Error('Gerber export failed');
return {updated,persist,consistent,schDrc,previous,renamed:{id:renamed.getState_PrimitiveId(),designator:renamed.getState_Designator(),uniqueId:renamed.getState_UniqueId(),x:renamed.getState_X(),y:renamed.getState_Y()},beforeTracks,afterTracks,pcbDrc};
