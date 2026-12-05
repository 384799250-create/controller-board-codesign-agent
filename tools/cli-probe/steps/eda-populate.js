const args = __CLI__.args;
const info = await eda.dmt_Project.getCurrentProjectInfo();
if (!info.friendlyName.startsWith('Codesign CLI Capability Probe')) throw new Error('Unexpected project');
const schematic = await eda.dmt_Schematic.getSchematicInfo(args.schematicId);
const page = schematic.page[0];
const identity = {projectId:info.uuid,schematicName:schematic.name,pageName:page.name};
function checked(result) {
  if (!result?.ok) throw new Error(JSON.stringify(result?.error || result));
  return result.value;
}
const device = await eda.lib_Device.getByLcscIds('C21190');
if (!device || device.otherProperty?.['Supplier Part'] !== 'C21190') throw new Error('Device lookup mismatch');
const symbolGeometry = await eda.lib_Symbol.getGeometry(device.symbol.uuid, device.symbol.libraryUuid);
if (!symbolGeometry) throw new Error('Missing symbol geometry');
const added = [];
for (const [designator,x] of [['R1',300],['R2',600]]) {
  const component = checked(await eda.sch_SourcePrimitiveComponent.add({...identity,libraryUuid:device.libraryUuid,name:device.name,x,y:400,designator}));
  const read = checked(await eda.sch_SourcePrimitiveComponent.get({...identity,designator}));
  const geometry = checked(await eda.sch_SourcePin.getGeometry({...identity,primitiveId:read.primitiveId || component.primitiveId}));
  added.push({component,read,geometry});
}
const persistence = checked(await eda.sch_SourceDocument.waitForPersistReady({projectId:info.uuid}));
const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) throw new Error('Document not ready');
const consistency = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000});
if (!consistency.ok) throw new Error('Consistency failed: '+JSON.stringify(consistency));
return {identity,pageId:page.uuid,symbolGeometry,added,persistence,consistency,netlist:await eda.sch_Netlist.getNetlist(),drc:await eda.sch_Drc.check(true,false,true)};
