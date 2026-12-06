const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const catalog = JSON.parse(fs.readFileSync(path.join(root,'codesign_agent/catalog/esp32s3-n8r8.json')));
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(root,'codesign_agent/eda/library.js'),'utf8'), context);
const expected = catalog.parts.C492403;
function device() {
  return {uuid:expected.device_uuid, libraryUuid:expected.library_uuid, name:expected.name,
    association:{symbol:{uuid:expected.symbol_uuid}, footprint:{uuid:expected.footprint_uuid}},
    property:{supplierId:expected.lcsc_id, manufacturerId:expected.manufacturer_part,
      otherProperty:{Name:'={Value}', Value:'100nF', Symbol:'internal', Footprint:'internal', 'Unique ID':'internal'}}};
}
test('exact pinned identity is accepted', () => {
  assert.equal(context.pinnedDevice(device(),expected).symbol.uuid, expected.symbol_uuid);
});
test('part, package, symbol and manufacturer changes all block', () => {
  for (const mutate of [d=>d.uuid='other',d=>d.libraryUuid='other',d=>d.name='other',
    d=>d.property.supplierId='C999',d=>d.property.manufacturerId='other',
    d=>d.association.symbol.uuid='other',d=>d.association.footprint.uuid='other']) {
    const d=device();mutate(d);
    assert.throws(()=>context.pinnedDevice(d,expected), /Pinned library identity changed/);
  }
});
test('library display expressions survive without internal properties', () => {
  const properties=context.businessProperties(device(),'C2');
  assert.equal(properties.Name,'={Value}');
  assert.equal(properties.Value,'100nF');
  assert.equal(properties.Designator,'C2');
  for(const key of ['Symbol','Footprint','Unique ID'])assert.equal(properties[key],undefined);
});
test('real generator blocks a changed library before project creation', async () => {
  let created=false;
  const eda={sys_Environment:{getEditorCurrentVersion:()=> '4.1.126'},
    sys_FileSystem:{getProjectsPaths:async()=>['root']},
    lib_Device:{get:async()=>{const d=device(); d.uuid='wrong';return d;}},
    dmt_Project:{createProject:async()=>{created=true;}}};
  const plan={parts:[{lcsc_id:'C492403',expected}]};
  const code=fs.readFileSync(path.join(root,'codesign_agent/eda/library.js'),'utf8')+'\n'+
    fs.readFileSync(path.join(root,'codesign_agent/eda/generate.js'),'utf8');
  const run=new Function('eda','plan','projectName','return (async()=>{'+code+'})()');
  await assert.rejects(run(eda,plan,'test'), /Pinned library identity changed/);
  assert.equal(created,false);
});
