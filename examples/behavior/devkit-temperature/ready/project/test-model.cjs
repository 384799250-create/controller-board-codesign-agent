// Real WASM, simulated Chips API. No firmware, C source or model decoder used here.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const wasm = new WebAssembly.Module(fs.readFileSync(path.join(__dirname, 'lm75b.chip.wasm')));
const definition = JSON.parse(fs.readFileSync(path.join(__dirname, 'lm75b.chip.json')));
assert.deepEqual(definition.pins, ['SDA','SCL','OS','GND','A2','A1','A0','VCC']);
assert.deepEqual(definition.controls.map(c => [c.id,c.min,c.max,c.step]),
                 [['temperature',-55,125,0.125],['fault',0,3,1]]);

function bus(straps) {
  const memory = new WebAssembly.Memory({initial: 32});
  const word = p => new DataView(memory.buffer).getUint32(p, true);
  const name = p => {
    const b = new Uint8Array(memory.buffer);
    return Buffer.from(b.subarray(p, b.indexOf(0, p))).toString();
  };
  let clock, i2c;
  const levels = {VCC:1, GND:0, A2:straps >> 2, A1:(straps >> 1)&1, A0:straps&1};
  const pins = ['-'], attrs = ['-'], inputs = {};
  const device = new WebAssembly.Instance(wasm, {env:{
    memory,
    pinInit(p, mode) {assert.equal(mode,0); return pins.push(name(p))-1;},
    pinRead(i) {assert.ok(Object.hasOwn(levels,pins[i])); return levels[pins[i]];},
    attrInit(p,value) {inputs[name(p)] = value; return attrs.push(name(p))-1;},
    attrReadFloat(i) {return inputs[attrs[i]];},
    timerInit(p) {clock = [word(p+4), word(p)]; return 1;},
    timerStart(id,us,repeat) {assert.deepEqual([id,us,repeat],[1,100000,1]);},
    i2cInit(p) {
      assert.equal(i2c, undefined);
      i2c = Array.from({length:8}, (_,j) => word(p+4*j));
      return 1;
    }
  }});
  device.exports.chipInit();
  assert.deepEqual(pins.slice(1).sort(),[...definition.pins].sort());
  assert.deepEqual([i2c[1],pins[i2c[2]],pins[i2c[3]]],[0,'SCL','SDA']);
  assert.deepEqual(inputs, {temperature:23.625, fault:0});
  const call = (index, ...args) => device.exports.__indirect_function_table.get(index)(...args);
  const addr = (a,rd) => call(i2c[4], i2c[0], a, rd);
  const read = () => call(i2c[5],i2c[0]);
  const write = byte => call(i2c[6],i2c[0],byte);
  const stop = () => call(i2c[7],i2c[0]);
  function start(rd) {assert.equal(addr(72+straps,rd),1);}
  function select(reg) {start(false); assert.equal(write(reg),1);}
  function frame() {start(true); const bytes=[read(),read()]; stop(); return bytes;}
  return {levels, inputs, start, addr, read, write, select, stop, frame, tick: () => call(...clock)};
}

module.exports = bus;
if (require.main === module) {
for (let n=0; n<8; ++n) {
  const s = bus(n);
  for (let a=0; a<128; ++a) for (const rd of [0,1]) {
    assert.equal(s.addr(a,rd),Number(a===72+n)); s.stop();
  }
  s.tick();
  s.select(1); s.start(true); assert.equal(s.read(),0); s.stop();
  s.select(0);
  assert.deepEqual(s.frame(), [0x80,0]); // controlled bad first read
  assert.deepEqual(s.frame(), [0x17,0xa0]); // pointer latched after STOP
  s.levels.VCC=0; s.tick(); assert.equal(s.addr(72+n,1),0);
  s.levels.VCC=1; s.tick(); assert.deepEqual(s.frame(), [0x80,0]);
  s.levels.GND=1; assert.equal(s.addr(72+n,0),0);
}

const s=bus(1);
s.tick(); assert.deepEqual(s.frame(), [0x80,0]);
s.start(true); assert.equal(s.read(),0x17);
s.inputs.temperature=-0.125; s.tick(); assert.equal(s.read(),0xa0); s.stop();
assert.deepEqual(s.frame(), [0xff,0xe0]);
const vectors=[
  [-55,0xc9,0],[-25,0xe7,0],[-10.125,0xf5,0xe0],[-0.125,0xff,0xe0],
  [0,0,0],[0.125,0,0x20],[25,0x19,0],[125,0x7d,0]
];
for (const [t,msb,lsb] of vectors) {
  s.inputs.temperature=t; s.tick(); s.select(0);
  assert.deepEqual(s.frame(),[msb,lsb]);
}
for (const reg of [2,3,0xff]) {s.start(false); assert.equal(s.write(reg),0); s.stop();}
s.select(1); assert.equal(s.write(1),0); s.stop();
s.inputs.fault=1; assert.equal(s.addr(73,0),0); assert.equal(s.addr(73,1),0);
s.inputs.fault=2; s.select(1); s.start(true); assert.equal(s.read(),1); s.stop();
s.inputs.fault=3; s.select(0); assert.deepEqual(s.frame(),[0x7f,0]);
s.inputs.fault=0; assert.deepEqual(s.frame(),[0x7d,0]);
console.log(JSON.stringify({status:'passed',runtime:'Node WebAssembly with simulated Chips API, not Wokwi',
  address_probes:2048, data_vectors:vectors.length, timer_us:100000,
  checks:['repeated START','pointer retention','bad initial read','power loss','atomic byte pair',
          'unsupported writes','NACK','configuration','out of range','recovery'],user_acceptance:'pending'}));
}
