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
