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

function canonicalPin(number, name) {
  if (number==='41' && name==='EPAD') return 'GND';
  if (number==='36' && ['IO44','GPIO44'].includes(name)) return 'RXD0';
  if (number==='37' && ['IO43','GPIO43'].includes(name)) return 'TXD0';
  return name.replace(/^GPIO([0-9]+)$/, 'IO$1');
}

function validateFamilySymbol(geometry, family) {
  if (!geometry || !Array.isArray(geometry.pins) || geometry.pins.length!==Object.keys(family.pin_map).length)
    throw new Error('FAMILY_PIN_COUNT');
  const seen=new Set(), coordinates=new Set(), pins={};
  for (const p of geometry.pins) {
    if (seen.has(p.pinNumber) || typeof p.pinName!=='string'
        || family.pin_map[p.pinNumber]!==canonicalPin(p.pinNumber,p.pinName)) throw new Error('FAMILY_PIN_MAP');
    if (![p.x,p.y].every(Number.isFinite) || !['left','right','top','bottom'].includes(p.side)) throw new Error('FAMILY_PIN_GEOMETRY');
    const xy=JSON.stringify([p.x,p.y]);
    if (coordinates.has(xy)) throw new Error('FAMILY_PIN_COLLISION');
    coordinates.add(xy); seen.add(p.pinNumber); pins[p.pinNumber]=p.pinName;
  }
  const b=geometry.fullBBox,e=family.symbol_envelope;
  if (!b || ![b.minX,b.maxX,b.minY,b.maxY].every(Number.isFinite)
      || b.minX>b.maxX || b.minY>b.maxY || b.minX<e.min_x || b.maxX>e.max_x || b.minY<e.min_y || b.maxY>e.max_y)
    throw new Error('FAMILY_SYMBOL_ENVELOPE');
  return pins;
}

function footprintSignature(geometry) {
  if (!geometry || !Array.isArray(geometry.pads) || !geometry.bodyBBox) throw new Error('FAMILY_FOOTPRINT_MISSING');
  const number=n=>{if(!Number.isFinite(n))throw new Error('FAMILY_FOOTPRINT_NUMBER');return Math.round(n*1e6)/1e6;};
  const b=geometry.bodyBBox;
  const pads=geometry.pads.map(p=>({padNumber:p.padNumber,shape:p.shape,type:p.type,plated:p.plated,
    x:number(p.x),y:number(p.y),rotation:number(p.rotation),width:number(p.width),height:number(p.height),
    layerIds:[...p.layerIds].sort((a,b)=>a-b)}));
  pads.sort((a,b)=>Number(a.padNumber)-Number(b.padNumber)||a.x-b.x||a.y-b.y);
  return {bodyBBox:{minX:number(b.minX),minY:number(b.minY),maxX:number(b.maxX),maxY:number(b.maxY)},pads};
}

function familyDevice(device, model, family) {
  if (!device || device.libraryUuid!==family.trusted_library_uuid || typeof device.name!=='string'
      || !device.name || !device.uuid || device.property?.manufacturerId!==model
      || !String(device.property?.manufacturer||'').toUpperCase().startsWith(family.manufacturer)
      || String(device.property?.supplier||'').toUpperCase()!=='LCSC'
      || !/^C[1-9][0-9]*$/.test(device.property?.supplierId||'')
      || !device.association?.symbol?.uuid || !device.association?.footprint?.uuid
      || device.association.symbol.libraryUuid!==family.trusted_library_uuid
      || device.association.footprint.libraryUuid!==family.trusted_library_uuid)
    throw new Error('FAMILY_DEVICE_IDENTITY');
  return {...device,symbol:device.association.symbol,footprint:device.association.footprint};
}
