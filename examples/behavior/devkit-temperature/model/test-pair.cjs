// Connect separate WASM builds of the real sample() driver and the sensor model.
// A transaction bridge only: no CPU, ESP-IDF controller, Wokwi or physical emulation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const sensor = require('./test-model.cjs');
const unused = () => { throw Error('Unexpected stdio in the polling driver'); };
const pairs = [];

for (const rev of [48,49]) for (const strap of [0,1]) {
  const part = sensor(strap);
  const target = parseInt(String(rev),16);
  const code = fs.readFileSync(path.join(__dirname, 'driver-'+rev+'.wasm'));
  let timeout=false;
  const results = [];
  const {exports:app} = new WebAssembly.Instance(new WebAssembly.Module(code), {
    wasi_snapshot_preview1: {fd_close:unused, fd_seek:unused, fd_write:unused},
    bus: {transfer(sda,scl,address,hz,reg,ptr,count) {
      assert.deepEqual([sda,scl,address,hz],[8,9,target,100000]);
      assert.ok((reg===0 && count===2) || (reg===1 && count===1));
      if (timeout) return 2;
      if (!part.addr(address,0) || !part.write(reg) || !part.addr(address,1)) {
        part.stop(); return 1;
      }
      const buf=new Uint8Array(app.memory.buffer,ptr,count);
      for (let n=0;n<count;++n) buf[n]=part.read();
      part.stop(); return 0;
    }}
  });
  const poll = (status,mc=0) => {
    for(let i=0;i<10;i++) part.tick();
    const row = [['sample','prime','io','timeout','config','range'][app.poll()],app.value()];
    assert.deepEqual(row,[status,mc]);
    results.push(row);
  };
  if (target!==0x48+strap) {
    poll('io'); poll('io');
  } else {
    poll('prime'); poll('sample',23625);
    part.inputs.temperature=-10.125; poll('sample',-10125);
    part.inputs.fault=1; poll('io'); poll('io');
    part.inputs.fault=0; poll('prime'); poll('sample',-10125);
    part.inputs.fault=2; poll('config');
    part.inputs.fault=0; poll('prime'); poll('sample',-10125);
    part.inputs.fault=3; poll('range');
    part.inputs.fault=0; part.inputs.temperature=125; poll('prime'); poll('sample',125000);
    timeout=true; poll('timeout');
    timeout=false; part.inputs.temperature=-55; poll('prime'); poll('sample',-55000);
    part.levels.VCC=0; poll('io');
    part.levels.VCC=1; part.inputs.temperature=-0.125; poll('prime'); poll('sample',-125);
  }
  pairs.push({driver:'0x'+rev,board:'0x'+(48+strap),results});
}
console.log(JSON.stringify({status:'passed',runtime:'Driver and chip WASM with Node transaction bridge, not Wokwi',
  pairs,physical:'not_run',user:'pending'}));
