// One bounded operation per invocation. Never create a project or a document.
const a = __CLI__.args;
const requireOK = (v, msg) => { if (!v) throw new Error(msg); return v; };
const source = r => { requireOK(r?.ok, JSON.stringify(r?.error)); return r.value; };
const tab = await eda.dmt_EditorControl.openDocument(a.board ? a.pcbId : a.pageId);
requireOK(tab && await eda.dmt_EditorControl.waitForDocumentReady(tab), 'Document not ready');
const info = await eda.dmt_Project.getCurrentProjectInfo();
requireOK(info.uuid === a.projectId && await eda.dmt_Project.waitForReady(a.path, 5000),
          'Active project differs from working copy');
const identity = {projectId: info.uuid, schematicName: 'Schematic1', pageName: 'P1'};

async function encode(file) {
  requireOK(file?.size, 'Empty JLCEDA export');
  const b64 = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
  return {name: file.name, size: file.size, b64};
}

if (!a.board) {
  const part = source(await eda.sch_SourcePrimitiveComponent.get({...identity, designator: 'U1'}));
  const pins = source(await eda.sch_SourcePin.getGeometry({...identity, primitiveId: part.primitiveId}));
  if (a.edits) {
    const {wires, caption} = a.edits;
    for (const edit of wires) {
      const w = await eda.sch_PrimitiveWire.get(edit.wire);
      requireOK(w && w.getState_Net() === edit.from &&
                JSON.stringify(w.getState_Line()) === JSON.stringify(edit.line), 'Wire identity/geometry changed');
    }
    const label = await eda.sch_PrimitiveText.get(caption.id);
    requireOK(label?.getState_Content() === caption.from, 'Interface caption changed');
    for (const edit of wires) {
      requireOK(await eda.sch_PrimitiveWire.modify(edit.wire, {net: edit.to}), 'Net edit rejected');
      const w = await eda.sch_PrimitiveWire.get(edit.wire);
      requireOK(w?.getState_Net() === edit.to, 'Wire write did not apply');
    }
    requireOK(await eda.sch_PrimitiveText.modify(caption.id, {content: caption.to}), 'Caption edit rejected');
    requireOK(await eda.sch_Document.save(), 'Schematic save failed');
    source(await eda.sch_SourceDocument.waitForPersistReady({projectId: info.uuid}));
  }
  const consistent = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 60000});
  requireOK(consistent.ok, 'Schematic read model not consistent');
  const texts = (await eda.sch_PrimitiveText.getAll()).map(t => ({
    id: t.getState_PrimitiveId(), content: t.getState_Content(), x: t.getState_X(), y: t.getState_Y()
  }));
  const netlist = JSON.parse(await eda.sch_Netlist.getNetlist('JLCEDA'));
  const exports = {bom: await encode(await eda.sch_ManufactureData.getBomFile('bom', 'csv'))};
  if (a.export) {
    exports.netlist = await encode(await eda.sch_ManufactureData.getNetlistFile('netlist', 'JLCEDA'));
    exports.schematic = await encode(await eda.sch_ManufactureData.getPngFile('schematic', {width: 2400}));
  }
  return {pins, texts, netlist, exports, drc: await eda.sch_Drc.check(true, false, true),
          passed: await eda.sch_Drc.check(true, false, false)};
}

const drc = () => eda.pcb_Drc.checkDetailed({includeGroups: true});
if (a.importChanges) {
  requireOK(await eda.pcb_Document.importChanges(undefined, true), 'ECO failed');
  const components = await eda.pcb_PrimitiveComponent.getAll();
  const u1 = components.find(c => c.getState_Designator() === 'U1');
  return {drc: await drc(), pads: (await u1.getAllPins()).map(p => [p.getState_PadNumber(), p.getState_Net()])};
}
if (a.patch) {
  const remove = [];
  for (const [id, r] of Object.entries(a.patch.remove)) {
    const l = await eda.pcb_PrimitiveLine.get(id);
    requireOK(l && !l.getState_PrimitiveLock() && l.getState_Layer() === 1 &&
              l.getState_LineWidth() === 10 && l.getState_Net() === r.netName &&
              [l.getState_StartX(), l.getState_StartY(), l.getState_EndX(), l.getState_EndY()]
                .every((x, i) => Math.abs(x - [r.startX, r.startY, r.endX, r.endY][i]) < 0.00001),
              'Local copper no longer matches approved path');
    remove.push(l);
  }
  requireOK(await eda.pcb_PrimitiveLine.delete(remove), 'Track deletion failed');
  for (const [net, path] of Object.entries(a.patch.routes)) {
    for (let i = 1; i < path.length; ++i) {
      requireOK(await eda.pcb_PrimitiveLine.create(net, 1, ...path[i-1], ...path[i], 10, false), 'Route failed');
    }
  }
  const fills = await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
  requireOK(fills.length && await eda.pcb_Document.save(), 'Repour/save failed');
  return {poured: fills.length, drc: await drc()};
}

const components = [];
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  components.push({
    id: c.getState_PrimitiveId(), designator: c.getState_Designator(), unique: c.getState_UniqueId(),
    locked: c.getState_PrimitiveLock(), x: c.getState_X(), y: c.getState_Y(), rotation: c.getState_Rotation(),
    pads: (await c.getAllPins()).map(p => ({
      id: p.getState_PrimitiveId(), number: p.getState_PadNumber(), net: p.getState_Net(),
      x: p.getState_X(), y: p.getState_Y(), rotation: p.getState_Rotation(), layer: p.getState_Layer(),
      pad: p.getState_Pad(), hole: p.getState_Hole()
    }))
  });
}
const lines = (await eda.pcb_PrimitiveLine.getAll()).map(l => ({
  id: l.getState_PrimitiveId(), net: l.getState_Net(), layer: l.getState_Layer(),
  x: l.getState_StartX(), y: l.getState_StartY(), ex: l.getState_EndX(), ey: l.getState_EndY(),
  width: l.getState_LineWidth()
}));
const vias = (await eda.pcb_PrimitiveVia.getAll()).map(v => ({
  id: v.getState_PrimitiveId(), x: v.getState_X(), y: v.getState_Y(), net: v.getState_Net(),
  hole: v.getState_HoleDiameter(), diameter: v.getState_Diameter()
}));
const pours = (await eda.pcb_PrimitivePour.getAll()).map(p => ({
  net: p.getState_Net(), layer: p.getState_Layer(), source: p.getState_ComplexPolygon().getSource()
}));
const m = eda.pcb_ManufactureData;
const exports = {
  netlist: await encode(await m.getNetlistFile('netlist', 'JLCEDA')),
  bom: await encode(await m.getBomFile('bom', 'csv')),
  placement: await encode(await m.getPickAndPlaceFile('placement', 'csv', 'mm'))
};
if (a.export) {
  exports.gerber = await encode(await m.getGerberFile('gerber'));
  exports.ipc356 = await encode(await m.getIpcD356AFile('ipc356'));
  exports.pdf = await encode(await m.getPdfFile('layout'));
}
return {exports, readback: {components, lines, vias, pours, stackup: await eda.pcb_Layer.getStackup(),
        rules: await eda.pcb_Drc.getCurrentRuleConfiguration(), drc: await drc()}};
