const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.resolve(__dirname,'..');
const read=p=>JSON.parse(fs.readFileSync(path.join(root,p)));
const actual=read('tests/fixtures/runtime-match-cad.json');
const family=read('codesign_agent/catalog/esp32s3-wroom1-family.json');
family.profile_sha256='profile-test';
const request={model:actual.device.property.manufacturerId,family};
const library=fs.readFileSync(path.join(root,'codesign_agent/eda/library.js'),'utf8');
const resolver=fs.readFileSync(path.join(root,'codesign_agent/eda/resolve.js'),'utf8');
const context=vm.createContext({});vm.runInContext(library,context);
const run=new Function('eda','request','cached','return (async()=>{'+library+'\n'+resolver+'})()');
function mock(devices=[structuredClone(actual.device)]) {
  const calls={get:0,search:0,symbol:0,footprint:0,writes:0};
  const eda={lib_Device:{
    searchByProperties:async()=>[],
    search:async()=>{calls.search++;return devices.map(d=>({uuid:d.uuid,libraryUuid:d.libraryUuid}));},
    get:async(id)=>{calls.get++;return devices.find(d=>d.uuid===id);}},
    lib_Symbol:{getGeometry:async()=>{calls.symbol++;return structuredClone(actual.symbol);}},
    lib_Footprint:{getGeometry:async()=>{calls.footprint++;return structuredClone(actual.footprint);}},
    dmt_Project:{createProject:async()=>{calls.writes++;throw Error('Unexpected write');}}};
  return {eda,calls};
}
test('real N16R8 library geometry satisfies family rules without pinned model UUIDs',()=>{
  const pins=context.validateFamilySymbol(actual.symbol,family);
  assert.equal(Object.keys(pins).length,41);
  assert.equal(context.familyDevice(actual.device,request.model,family).property.supplierId,'C2913202');
  assert.equal(JSON.stringify(context.footprintSignature(actual.footprint)),JSON.stringify(family.footprint_geometry));
});
test('wrong model, manufacturer, source library and supplier are rejected',()=>{
  for(const mutate of [d=>d.property.manufacturerId='ESP32-S3-WROOM-1-N8R8',d=>d.property.manufacturer='OTHER',
    d=>d.libraryUuid='other',d=>d.property.supplier='other',d=>d.property.supplierId='fake',d=>d.association.footprint.libraryUuid='other']) {
    const d=structuredClone(actual.device);mutate(d);
    assert.throws(()=>context.familyDevice(d,request.model,family),/FAMILY_DEVICE_IDENTITY/);
  }
});
test('pin count, mapping, duplicate numbers, collisions and unsupported symbol envelope block',()=>{
  for(const mutate of [s=>s.pins.pop(),s=>s.pins[0].pinName='3V3',s=>s.pins[0].pinNumber='2',
    s=>{s.pins[0].x=s.pins[1].x;s.pins[0].y=s.pins[1].y;},s=>s.fullBBox.maxX=500]) {
    const s=structuredClone(actual.symbol);mutate(s);
    assert.throws(()=>context.validateFamilySymbol(s,family),/FAMILY_/);
  }
});
test('empty exact-property search falls back to keyword discovery with strict postchecks',async()=>{
  const {eda,calls}=mock();const result=await run(eda,request,null);
  assert.equal(result.status,'matched');assert.equal(result.source,'live_search');
  assert.equal(result.expected.manufacturer_part,request.model);
  assert.equal(result.audit.searches[0].count,0);assert.equal(calls.writes,0);
});
test('two valid exact candidates are ambiguous and create no project',async()=>{
  const other=structuredClone(actual.device);other.uuid='another-identity';
  const {eda,calls}=mock([actual.device,other]);
  await assert.rejects(run(eda,request,null),/LIBRARY_AMBIGUOUS/);
  assert.equal(calls.writes,0);
});
test('changed pads, pad numbers or body dimensions reject before project creation',async()=>{
  for(const mutate of [g=>g.pads[0].width+=1,g=>g.pads[0].padNumber='99',g=>g.pads.pop(),g=>g.bodyBBox.maxX+=1]) {
    const {eda,calls}=mock();const g=structuredClone(actual.footprint);mutate(g);
    eda.lib_Footprint.getGeometry=async()=>g;
    await assert.rejects(run(eda,request,null),/LIBRARY_NO_VERIFIED_MATCH/);
    assert.equal(calls.writes,0);
  }
});
test('cache reuse re-reads identity, symbol and footprint instead of inheriting checks',async()=>{
  const first=await run(mock().eda,request,null);
  const {eda,calls}=mock();
  eda.lib_Device.search=async()=>{throw Error('Cache should not search');};
  const result=await run(eda,request,{model:request.model,profile_sha256:family.profile_sha256,expected:first.expected});
  assert.equal(result.source,'cache_revalidated');
  assert.equal(calls.get,1);assert.equal(calls.symbol,1);assert.equal(calls.footprint,1);assert.equal(calls.writes,0);
});
test('stale cached locator is invalidated and rediscovered without using a wrong part',async()=>{
  const first=await run(mock().eda,request,null);first.expected.device_uuid='stale-id';
  const {eda,calls}=mock();const result=await run(eda,request,{model:request.model,profile_sha256:family.profile_sha256,expected:first.expected});
  assert.equal(result.audit.cache,'invalidated');assert.equal(result.source,'live_search');
  assert.equal(result.expected.device_uuid,actual.device.uuid);assert.equal(calls.writes,0);
});
test('incomplete bounded search cannot silently pick the first returned item',async()=>{
  const {eda,calls}=mock();eda.lib_Device.searchByProperties=async()=>Array(100).fill({uuid:actual.device.uuid,libraryUuid:actual.device.libraryUuid});
  await assert.rejects(run(eda,request,null),/LIBRARY_SEARCH_INCOMPLETE/);
  assert.equal(calls.writes,0);
});
