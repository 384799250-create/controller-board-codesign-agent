const {identity,outputDir} = __CLI__.args;
function checked(result) { if (!result?.ok) throw new Error(JSON.stringify(result?.error || result)); return result.value; }
const r1 = checked(await eda.sch_SourcePrimitiveComponent.get({...identity,designator:'R1'}));
const r2 = checked(await eda.sch_SourcePrimitiveComponent.get({...identity,designator:'R2'}));
const pin = (r,n) => r.pins.find(p=>p.pinNumber===n);
const a = pin(r1,'2'), b = pin(r2,'1'), c = pin(r2,'2'), d = pin(r1,'1');
const invalidWire = await eda.sch_SourcePrimitiveWire.add({...identity,line:[[100,100],[110,110]]});
if (invalidWire.ok || invalidWire.error.code !== 'WIRE_GEOMETRY_INVALID') throw new Error('Diagonal wire unexpectedly accepted');
const wires = [];
wires.push(checked(await eda.sch_SourcePrimitiveWire.add({...identity,line:[[a.x,a.y],[b.x,b.y]],net:'LINK'})));
wires.push(checked(await eda.sch_SourcePrimitiveWire.add({...identity,line:[[c.x,c.y],[c.x+40,c.y],[c.x+40,c.y+100],[d.x-40,c.y+100],[d.x-40,d.y],[d.x,d.y]],net:'RETURN'})));
const persistence = checked(await eda.sch_SourceDocument.waitForPersistReady({projectId:identity.projectId}));
const consistency = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000});
if (!consistency.ok) throw new Error('Consistency failed');
const netlist = JSON.parse(await eda.sch_Netlist.getNetlist('JLCEDA'));
const components = Object.values(netlist.components);
const readPins = {};
for (const component of components) readPins[component.props.Designator] = Object.fromEntries(Object.entries(component.pinInfoMap).map(([n,p])=>[n,p.net]));
if (components.length !== 2 || readPins.R1['2'] !== 'LINK' || readPins.R2['1'] !== 'LINK' || readPins.R1['1'] !== 'RETURN' || readPins.R2['2'] !== 'RETURN') throw new Error('Connectivity mismatch: '+JSON.stringify(readPins));
const violations = await eda.sch_Drc.check(true,false,true);
const passed = await eda.sch_Drc.check(true,false,false);
if (!Array.isArray(violations) || violations.length || !passed) throw new Error('Expected repaired schematic DRC to pass: '+JSON.stringify(violations));
const exports = [];
async function save(file,target) {
  if (!file?.size) throw new Error('Empty export: '+target);
  const path = outputDir + '/' + target;
  if (!(await eda.sys_FileSystem.saveFileToFileSystem(path,file))) throw new Error('Export save failed: '+path);
  exports.push({path,sourceName:file.name,size:file.size,type:file.type});
}
await save(await eda.sch_ManufactureData.getNetlistFile('probe-netlist','JLCEDA'),'probe-netlist.enet');
await save(await eda.sch_ManufactureData.getBomFile('probe-bom','csv'),'probe-bom.csv');
const png = await eda.sch_ManufactureData.getPngFile('probe-schematic',{width:1600});
await save(png,png.name.endsWith('.zip')?'probe-schematic.zip':'probe-schematic.png');
return {invalidWire,wires,persistence,consistency,readPins,violations,passed,exports};
