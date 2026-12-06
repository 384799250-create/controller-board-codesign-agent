const plan = {"plan_version": "0.1", "recipe": "esp32s3-external-io-v0.1", "tested_cli": "4.1.126.e878aa07", "project": {"id": "s3_gpio_changed", "title": "ESP32-S3 interface prototype with GPIO6 replacing GPIO4", "mode": "hardware_only", "purpose": "design"}, "parts": [{"designator": "U1", "lcsc_id": "C2913201", "x": 350, "y": 400, "expected": {"lcsc_id": "C2913201", "name": "ESP32-S3-WROOM-1-N8R8", "manufacturer_part": "ESP32-S3-WROOM-1-N8R8", "symbol_uuid": "0f5b8bcd233d4b90baae01db6ffbd66d", "footprint_uuid": "bacdc9b3530d4b9ca5f35adac008b474", "pins": {"1": "GND", "2": "3V3", "3": "EN", "4": "IO4", "5": "IO5", "6": "IO6", "7": "IO7", "8": "IO15", "9": "IO16", "10": "IO17", "11": "IO18", "12": "IO8", "13": "IO19", "14": "IO20", "15": "IO3", "16": "IO46", "17": "IO9", "18": "IO10", "19": "IO11", "20": "IO12", "21": "IO13", "22": "IO14", "23": "IO21", "24": "IO47", "25": "IO48", "26": "IO45", "27": "IO0", "28": "IO35", "29": "IO36", "30": "IO37", "31": "IO38", "32": "IO39", "33": "IO40", "34": "IO41", "35": "IO42", "36": "RXD0", "37": "TXD0", "38": "IO2", "39": "IO1", "40": "GND", "41": "GND"}, "device_uuid": "f1c4b28a063f4c649ca8e2a2600c5103", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "J1", "lcsc_id": "C492403", "x": 750, "y": 320, "expected": {"lcsc_id": "C492403", "name": "PZ254V-11-04P_C492403", "manufacturer_part": "PZ254V-11-04P", "symbol_uuid": "9ec93f639a874ee58b76ff14fa75d4ac", "footprint_uuid": "55a1ecf332f24bc1b8208f936e198213", "pins": {"1": "1", "2": "2", "3": "3", "4": "4"}, "device_uuid": "a8ab073886ea4fd18b9f67493056e243", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "J2", "lcsc_id": "C492403", "x": 750, "y": 470, "expected": {"lcsc_id": "C492403", "name": "PZ254V-11-04P_C492403", "manufacturer_part": "PZ254V-11-04P", "symbol_uuid": "9ec93f639a874ee58b76ff14fa75d4ac", "footprint_uuid": "55a1ecf332f24bc1b8208f936e198213", "pins": {"1": "1", "2": "2", "3": "3", "4": "4"}, "device_uuid": "a8ab073886ea4fd18b9f67493056e243", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "J3", "lcsc_id": "C492403", "x": 750, "y": 620, "expected": {"lcsc_id": "C492403", "name": "PZ254V-11-04P_C492403", "manufacturer_part": "PZ254V-11-04P", "symbol_uuid": "9ec93f639a874ee58b76ff14fa75d4ac", "footprint_uuid": "55a1ecf332f24bc1b8208f936e198213", "pins": {"1": "1", "2": "2", "3": "3", "4": "4"}, "device_uuid": "a8ab073886ea4fd18b9f67493056e243", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "R1", "lcsc_id": "C25804", "x": 200, "y": 650, "expected": {"lcsc_id": "C25804", "name": "0603WAF1002T5E", "manufacturer_part": "0603WAF1002T5E", "symbol_uuid": "e23085a8f904493eb2ce369cbc1b267c", "footprint_uuid": "50b4943912284dab97752312e589e9e2", "pins": {"2": "2", "1": "1"}, "device_uuid": "b948db94476e4027ac8953235755ec96", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "R2", "lcsc_id": "C25804", "x": 680, "y": 220, "expected": {"lcsc_id": "C25804", "name": "0603WAF1002T5E", "manufacturer_part": "0603WAF1002T5E", "symbol_uuid": "e23085a8f904493eb2ce369cbc1b267c", "footprint_uuid": "50b4943912284dab97752312e589e9e2", "pins": {"2": "2", "1": "1"}, "device_uuid": "b948db94476e4027ac8953235755ec96", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "C1", "lcsc_id": "C15850", "x": 200, "y": 220, "expected": {"lcsc_id": "C15850", "name": "CL21A106KAYNNNE_C15850", "manufacturer_part": "CL21A106KAYNNNE", "symbol_uuid": "5f9529790e034d94aefbb6c46308260a", "footprint_uuid": "ccb32feceadc4298b406326a506ce8e7", "pins": {"2": "2", "1": "1"}, "device_uuid": "8c1f4a9e9d204b148b36ce719c891bd1", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "C2", "lcsc_id": "C14663", "x": 440, "y": 220, "expected": {"lcsc_id": "C14663", "name": "CC0603KRX7R9BB104", "manufacturer_part": "CC0603KRX7R9BB104", "symbol_uuid": "061a2c804ac94030b09af596bddca03c", "footprint_uuid": "76d6c29a47804db487f8a92b2621751b", "pins": {"1": "1", "2": "2"}, "device_uuid": "96b39256cc3f4d80bd3b503deb4f3328", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}, {"designator": "C3", "lcsc_id": "C15849", "x": 440, "y": 650, "expected": {"lcsc_id": "C15849", "name": "CL10A105KB8NNNC", "manufacturer_part": "CL10A105KB8NNNC", "symbol_uuid": "e92a0c4e0c82442c95b9f681928ac7a5", "footprint_uuid": "76d6c29a47804db487f8a92b2621751b", "pins": {"2": "2", "1": "1"}, "device_uuid": "f4744ff7405a46a48e360c2c6fadeca3", "library_uuid": "0819f05c4eef4c71ace90d822a990e87"}}], "nets": {"VDD33": ["U1.2", "J1.1", "J3.1", "R1.1", "R2.1", "C1.1", "C2.1"], "GND": ["U1.1", "U1.40", "U1.41", "J1.2", "J3.2", "C1.2", "C2.2", "C3.2"], "EN": ["U1.3", "J1.3", "R1.2", "C3.1"], "BOOT": ["U1.27", "J1.4", "R2.2"], "UART_TX": ["U1.37", "J3.3"], "UART_RX": ["U1.36", "J3.4"], "OUT_A": ["U1.6", "J2.1"], "OUT_B": ["U1.5", "J2.2"]}, "assignments": [{"spec_net": "out_a", "net": "OUT_A", "gpio": 6, "module_pin": "6", "header_pin": "1"}, {"spec_net": "out_b", "net": "OUT_B", "gpio": 5, "module_pin": "5", "header_pin": "2"}], "contract": {"contract_version": "0.1", "project": {"id": "s3_gpio_changed", "title": "ESP32-S3 interface prototype with GPIO6 replacing GPIO4", "mode": "hardware_only", "purpose": "design"}, "basis": "declared_spec_only", "facts": [{"id": "module_model", "status": "confirmed", "value": "ESP32-S3-WROOM-1-N8R8", "sources": ["module_datasheet"], "question": null}, {"id": "header_model", "status": "confirmed", "value": "PZ254V-11-04P_C492403", "sources": ["library"], "question": null}, {"id": "supply_range", "status": "confirmed", "value": {"min_v": 3.2, "max_v": 3.4}, "sources": ["requirements"], "question": null}, {"id": "allowed_supply", "status": "confirmed", "value": {"min_v": 3.0, "max_v": 3.6}, "sources": ["module_datasheet"], "question": null}, {"id": "signal_range", "status": "confirmed", "value": {"min_v": 0, "max_v": 3.4}, "sources": ["requirements"], "question": null}, {"id": "logic_accept", "status": "confirmed", "value": {"min_v": 0, "max_v": 3.6}, "sources": ["module_datasheet"], "question": null}, {"id": "module_budget_ma", "status": "confirmed", "value": 500, "sources": ["requirements"], "question": null}, {"id": "header_budget_ma", "status": "confirmed", "value": 0, "sources": ["requirements"], "question": null}, {"id": "supply_capacity_ma", "status": "confirmed", "value": 600, "sources": ["requirements"], "question": null}, {"id": "behavior", "status": "confirmed", "value": "Route two declared GPIO outputs to external header pins; no runtime behavior is implemented.", "sources": ["requirements"], "question": null}, {"id": "failure", "status": "confirmed", "value": "Hardware interface prototype only; leave external load disconnected until firmware startup state and current limits are separately validated.", "sources": ["requirements"], "question": null}, {"id": "acceptance", "status": "confirmed", "value": "Read back GPIO6 to header pin1 and GPIO5 to header pin2 from the actual generated netlist; re-open and repeat checks.", "sources": ["requirements"], "question": null}], "sources": [{"id": "module_datasheet", "kind": "datasheet", "description": "https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf v1.8 pp11-12,41"}, {"id": "library", "kind": "reference", "description": "Pinned real LCSC module C2913201 and header C492403; symbol pin mappings checked via EDA."}, {"id": "requirements", "kind": "requirement", "description": "Engineering validation specification, not end-user hardware: external regulated 3.3V +/-0.1V with >=600mA capability; reserve 500mA for module. Header load is unspecified and must not be used to power a peripheral from this budget. Expose GPIO6 and GPIO5 with UART and boot/reset access. No firmware or PCB is requested in this stage."}], "components": [{"id": "main", "role": "controller", "model_fact": "module_model", "rail": "logic", "current_ma_fact": "module_budget_ma", "supply_voltage_fact": "allowed_supply"}, {"id": "io_header", "role": "connector", "model_fact": "header_model", "rail": "logic", "current_ma_fact": "header_budget_ma", "supply_voltage_fact": "allowed_supply"}], "rails": [{"id": "logic", "voltage_fact": "supply_range", "capacity_ma_fact": "supply_capacity_ma"}], "pins": [{"id": "gpio_a", "component": "main", "name": "GPIO6", "kind": "gpio", "direction": "output", "voltage_fact": "signal_range"}, {"id": "gpio_b", "component": "main", "name": "GPIO5", "kind": "gpio", "direction": "output", "voltage_fact": "signal_range"}, {"id": "header_a", "component": "io_header", "name": "1", "kind": "signal", "direction": "passive", "voltage_fact": "logic_accept"}, {"id": "header_b", "component": "io_header", "name": "2", "kind": "signal", "direction": "passive", "voltage_fact": "logic_accept"}], "nets": [{"id": "out_a", "kind": "signal", "pins": ["gpio_a", "header_a"]}, {"id": "out_b", "kind": "signal", "pins": ["gpio_b", "header_b"]}], "resources": [], "functions": [{"id": "external_io", "description": "Expose selected controller GPIO through a connector", "components": ["main", "io_header"], "nets": ["out_a", "out_b"], "behavior_fact": "behavior", "failure_fact": "failure", "acceptance_fact": "acceptance"}], "constraints": {"mechanical_fact": null, "cost_fact": null}, "firmware": null, "checks_not_run": {"part_support": "not_run", "eda": "not_run", "schematic_drc": "not_run", "pcb_drc": "not_run", "format": "not_run", "firmware_build": "not_run", "hardware_test": "not_run"}}, "sources": [{"id": "module_datasheet", "url": "https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf", "version": "1.8", "pages": [11, 12, 41], "retrieved_on": "2026-12-06", "sha256": "27d71971da07c280c6068d08c74720d1a25b8f20cf8494dc1765bdd28d40d435"}, {"id": "hardware_guidelines", "url": "https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html", "retrieved_on": "2026-12-06", "applied": "external supply >=500mA, input bulk capacitor >=10uF; EN RC recommendation cross-checked against module datasheet p41"}, {"id": "library", "description": "Actual JLCEDA getByLcscIds and LIB_Symbol.getGeometry readback on 2026-12-06; default symbol electric direction is not treated as a reliable electrical rule."}], "unused_policy": "explicit NC only for unused module IO and unused J2 contacts; never power/EN/boot/UART", "limits": ["原理图接口原型，不是可直接生产的主控板。", "外接稳压电源；没有稳压器、USB口、ESD器件或自动下载电路。", "EN 的 10k/1uF 与 10uF/100nF 供电去耦为参考值，仍需实板时序和供电测试。", "无外部负载、电流驱动或上电默认状态验证；GPIO 不可用于直接驱动大电流负载。", "器件库的引脚电气类型有 Undefined，DRC 不能替代独立引脚与电气规则。", "未生成 PCB 或固件，未执行编译、射频/时序/实板验证。"]};
const projectName = "Codesign-s3_gpio_changed-8e2e2d9969";
// Used in the real editor and exercised with recorded library responses in tests.
function pinnedDevice(device, expected) {
  if (!device || device.uuid !== expected.device_uuid || device.libraryUuid !== expected.library_uuid
      || device.name !== expected.name || device.property?.supplierId !== expected.lcsc_id
      || device.property?.manufacturerId !== expected.manufacturer_part
      || device.association?.symbol?.uuid !== expected.symbol_uuid
      || device.association?.footprint?.uuid !== expected.footprint_uuid)
    throw new Error('Pinned library identity changed: ' + expected.lcsc_id);
  return {...device, symbol:device.association.symbol, footprint:device.association.footprint};
}

function businessProperties(device, designator) {
  const reserved = new Set(['Symbol','SymbolName','Device','DeviceName','Devices',
    'Footprint','FootprintName','Footprints','Unique ID']);
  // Keep the library's Name expression (e.g. ={Value}), not the lookup name.
  return {...Object.fromEntries(Object.entries(device.property.otherProperty).filter(([key])=>!reserved.has(key))),
    Designator:designator};
}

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
  if (part.designator === 'C2') checked(await eda.sch_SourcePrimitiveComponent.updateAttribute({...identity,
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
  if (!endpoint.startsWith('U1.') && !endpoint.startsWith('J2.')) throw new Error('Unexpected unconnected support circuit pin');
  checked(await eda.sch_SourcePin.setNoConnect({...identity,primitiveId:pin.primitiveId,pinId:pin.pinId,noConnect:true}));
  noConnect.push({endpoint,pinName:pin.pinName,reason:'not used by this limited interface recipe'});
}
for (const [text,x,y] of [
  ['SCHEMATIC PROTOTYPE - EXTERNAL REGULATED 3.3V >=500mA',140,750],
  ['U1: '+plan.parts[0].expected.name,260,580],
  ['J1: 3V3 / GND / EN / BOOT (1..4)',700,380],
  ['J2: digital outputs (1..4)',700,530],
  ['J3: 3V3 / GND / UART TX / RX (1..4)',700,680]])
  checked(await eda.sch_SourcePrimitiveText.add({...identity,text,x,y}));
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
