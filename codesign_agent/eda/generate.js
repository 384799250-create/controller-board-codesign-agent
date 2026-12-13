// `plan` and `projectName` are serialized into this file by the Python driver.
const checked = result => {
  if (!result?.ok) throw new Error(JSON.stringify(result?.error || result));
  return result.value;
};
const runtime = eda.sys_Environment.getEditorCurrentVersion();
if (runtime !== '4.1.126') throw new Error('Unsupported editor runtime: ' + runtime);
const roots = await eda.sys_FileSystem.getProjectsPaths();
if (!roots.length) throw new Error('No writable local project roots');
const devices = {}, geometries = {};
const expansion = plan.recipe === 'devkitc-lm75b-v1';
// Read-only preflight before creating a project. Never fuzzy-match a replacement.
for (const part of plan.parts) {
  if (devices[part.lcsc_id]) continue;
  const expected = part.expected;
  const device = pinnedDevice(await eda.lib_Device.get(expected.device_uuid, expected.library_uuid), expected);
  const geometry = await eda.lib_Symbol.getGeometry(device.symbol.uuid, device.symbol.libraryUuid);
  if (!geometry || geometry.pins.length !== Object.keys(expected.pins).length) throw new Error('Symbol pin count changed');
  for (const pin of geometry.pins) {
    if (expected.pins[pin.pinNumber] !== pin.pinName) throw new Error('Symbol pin mapping changed');
  }
  if (expansion) {
    const pads = (await eda.lib_Footprint.getGeometry(device.footprint.uuid, device.footprint.libraryUuid)).pads;
    if (device.property.manufacturer !== expected.manufacturer || device.property.supplier !== 'LCSC' ||
        [device.symbol, device.footprint].some(d => d.libraryUuid !== expected.library_uuid) ||
        Object.entries(expected.properties).some(([k,v]) => device.property.otherProperty[k] !== v) ||
        pads.length !== expected.pads.length || expected.pads.some(p => {
          const pad = pads.find(row => row.padNumber === p.padNumber);
          return !pad || Object.keys(p).some(k => JSON.stringify(pad[k]) !== JSON.stringify(p[k]));
        })) throw new Error('Unreviewed part or land pattern: ' + part.lcsc_id);
  }
  devices[part.lcsc_id] = device;
  geometries[part.lcsc_id] = geometry;
}
const uuid = await eda.dmt_Project.createProject(projectName, undefined, undefined, undefined,
  'Generated from validated shared spec. Schematic prototype only; not production-ready.', undefined, 'eprj3');
if (!uuid) throw new Error('Project creation returned no ID');
if (!(await eda.dmt_Project.openProject(uuid)) || !(await eda.dmt_Project.waitForReady(uuid))) throw new Error('Project open/readiness failed');
const schematicId = await eda.dmt_Schematic.createSchematic();
if (!schematicId || !(await eda.dmt_Project.waitForReady(uuid))) throw new Error('Schematic create/readiness failed');
const schematic = await eda.dmt_Schematic.getSchematicInfo(schematicId);
if (!schematic?.page?.[0]) throw new Error('New schematic has no page');
const page = schematic.page[0];
const identity = {projectId:uuid,schematicName:schematic.name,pageName:page.name};
const placed = {}, allPins = {}, noConnect = [];
for (const part of plan.parts) {
  const device = devices[part.lcsc_id];
  const properties = businessProperties(device,part.designator);
  const added = checked(await eda.sch_SourcePrimitiveComponent.add({...identity,libraryUuid:device.libraryUuid,
    name:device.name,x:part.x,y:part.y,designator:part.designator,properties}));
  const read = checked(await eda.sch_SourcePrimitiveComponent.get({...identity,designator:part.designator}));
  const pins = checked(await eda.sch_SourcePin.getGeometry({...identity,primitiveId:added.primitiveId}));
  if (read.properties['Supplier Part'] !== part.lcsc_id
      || read.properties['Manufacturer Part'] !== part.expected.manufacturer_part
      || read.properties.Value !== device.property.otherProperty.Value)
    throw new Error('Placed component attributes differ from pinned device');
  // This library capacitor hides Name by default; expose its actual value below it.
  if (part.designator === (expansion ? 'C1' : 'C2')) checked(await eda.sch_SourcePrimitiveComponent.updateAttribute({...identity,
    primitiveId:added.primitiveId,key:'Name',valueVisible:true,keyVisible:false,x:part.x-10,y:part.y-12}));
  if (pins.length !== Object.keys(part.expected.pins).length) throw new Error('Placed pin count mismatch');
  placed[part.designator] = {primitiveId:added.primitiveId,uniqueId:read.properties['Unique ID'],lcsc_id:part.lcsc_id};
  for (const pin of pins) {
    if (part.expected.pins[pin.pinNumber] !== pin.pinName) throw new Error('Placed pin mismatch');
    allPins[part.designator+'.'+pin.pinNumber] = {...pin,primitiveId:added.primitiveId};
  }
}
const used = new Set();
for (const [net, endpoints] of Object.entries(plan.nets)) {
  for (const endpoint of endpoints) {
    const pin = allPins[endpoint];
    if (!pin || used.has(endpoint)) throw new Error('Missing or reused endpoint: '+endpoint);
    const vector = {left:[-1,0],right:[1,0],top:[0,1],bottom:[0,-1]}[pin.side];
    if (!vector) throw new Error('Unknown lead direction: '+pin.side);
    checked(await eda.sch_SourcePrimitiveWire.add({...identity,
      line:[[pin.x,pin.y],[pin.x+vector[0]*45,pin.y+vector[1]*45]],net}));
    used.add(endpoint);
  }
}
for (const [endpoint,pin] of Object.entries(allPins)) {
  if (used.has(endpoint)) continue;
  // All connected power/reset/boot/UART endpoints are fixed by the recipe.
  if (expansion ? endpoint !== 'U1.3' : !endpoint.startsWith('U1.') && !endpoint.startsWith('J2.')) throw new Error('Unexpected unconnected support circuit pin');
  checked(await eda.sch_SourcePin.setNoConnect({...identity,primitiveId:pin.primitiveId,pinId:pin.pinId,noConnect:true}));
  noConnect.push({endpoint,pinName:pin.pinName,reason:'not used by this limited interface recipe'});
}
const captions = expansion ? plan.annotations : [
  [`SCHEMATIC PROTOTYPE - EXTERNAL ${plan.supply.min_v}..${plan.supply.max_v}V >=${plan.supply.capacity_ma}mA`,140,750],
  ['U1: '+plan.parts[0].expected.manufacturer_part,260,Math.max(580,plan.parts[0].y+geometries[plan.parts[0].lcsc_id].fullBBox.maxY+80)],
  ['J1: 3V3 / GND / EN / BOOT (1..4)',700,380],
  [plan.output_caption,700,530],
  ['J3: 3V3 / GND / UART TX / RX (1..4)',700,680]];
for (const [text,x,y] of captions)
  checked(await eda.sch_SourcePrimitiveText.add({...identity,text,x,y}));
if (plan.pulldowns?.length)
  checked(await eda.sch_SourcePrimitiveText.add({...identity,text:`R3..R${2+plan.pulldowns.length}: 10k pulldowns`,x:970,y:750}));
const persistence = checked(await eda.sch_SourceDocument.waitForPersistReady({projectId:uuid}));
const tab = await eda.dmt_EditorControl.openDocument(page.uuid);
if (!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab))) throw new Error('Document not ready');
const consistency = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000});
if (!consistency.ok) throw new Error('Schematic model did not converge');
const netlist = JSON.parse(await eda.sch_Netlist.getNetlist('JLCEDA'));
const actualNets = {}, components = Object.values(netlist.components);
if (components.length !== plan.parts.length) throw new Error('Actual component count mismatch');
for (const component of components) {
  const designator = component.props.Designator;
  if (component.props['Supplier Part'] !== placed[designator]?.lcsc_id) throw new Error('Actual part supplier mismatch');
  for (const [number,pin] of Object.entries(component.pinInfoMap)) {
    if (pin.net) (actualNets[pin.net] ||= []).push(designator+'.'+number);
  }
}
if (JSON.stringify(Object.keys(actualNets).sort()) !== JSON.stringify(Object.keys(plan.nets).sort())) throw new Error('Network names mismatch');
for (const [net,endpoints] of Object.entries(plan.nets)) {
  if (JSON.stringify([...actualNets[net]].sort()) !== JSON.stringify([...endpoints].sort()))
    throw new Error('Actual connection mismatch: '+net+' / '+JSON.stringify(actualNets[net]));
}
const drc = await eda.sch_Drc.check(true,false,true);
const strictGate = await eda.sch_Drc.check(true,false,false);
if (!Array.isArray(drc) || drc.length || strictGate !== true) throw new Error('Schematic DRC did not pass: '+JSON.stringify(drc));
// Exports are returned through JSON; Python writes them under the requested output.
async function exportFile(file) {
  if (!file?.size) throw new Error('Empty export');
  const b64 = await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
  return {name:file.name,size:file.size,mime:file.type,b64};
}
return {projectId:uuid,projectName,roots,schematicId,schematicName:schematic.name,pageId:page.uuid,pageName:page.name,
  placed,noConnect,actualNets,persistence,consistency,drc,strictGate,
  exports:{bom:await exportFile(await eda.sch_ManufactureData.getBomFile('bom','csv')),
    netlist:await exportFile(await eda.sch_ManufactureData.getNetlistFile('netlist','JLCEDA')),
    schematic:await exportFile(await eda.sch_ManufactureData.getPngFile('schematic',{width:2200}))}};
