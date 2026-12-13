/* Execute the actual WASM against independent protocol vectors, without DUT code. */
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const binary = fs.readFileSync(path.join(__dirname, 'uart-fixture.chip.wasm'));
const module_ = new WebAssembly.Module(binary);

function instrument() {
  const memory = new WebAssembly.Memory({initial: 32});
  const pins = new Map(), values = new Map(), watches = new Map();
  const sent = []; let clock = 0, log = '', uart, timer, instance;
  const view = () => new DataView(memory.buffer);
  const str = p => {
    const bytes = new Uint8Array(memory.buffer); let end = p;
    while (bytes[end]) ++end;
    return Buffer.from(bytes.subarray(p, end)).toString();
  };
  const call = (index, ...args) => instance.exports.__indirect_function_table.get(index)(...args);
  const env = {
    memory,
    pinInit(p, mode) { const id = pins.size + 1; pins.set(str(p), id); values.set(id, mode === 2 ? 1 : 0); return id; },
    pinWatch(pin, p) { watches.set(pin, {data: view().getUint32(p, true), callback: view().getUint32(p + 8, true)}); return 1; },
    pinRead(pin) { return values.get(pin) || 0; },
    uartInit(p) { uart = {data: view().getUint32(p, true), rx: view().getInt32(p+4,true), tx:view().getInt32(p+8,true),
      baud:view().getUint32(p+12,true), callback:view().getUint32(p+16,true)}; return 1; },
    uartWrite(id, p, n) { sent.push(Buffer.from(new Uint8Array(memory.buffer, p, n)).toString()); return 1; },
    timerInit(p) { timer = {data:view().getUint32(p,true), callback:view().getUint32(p+4,true)}; return 1; },
    timerStart(id, micros, repeat) { assert.equal(micros, 10000); assert.equal(repeat,1); },
    getSimNanos() { return clock * 1e6; }
  };
  const wasi = {
    fd_close() { return 0; }, fd_seek() { return 0; }, fd_fdstat_get(fd,p) {view().setUint8(p,2);return 0;},
    fd_write(fd,p,n,written) {
      let count=0;
      for(let i=0;i<n;i++) {
        const ptr=view().getUint32(p+i*8,true), size=view().getUint32(p+i*8+4,true);
        log+=Buffer.from(new Uint8Array(memory.buffer,ptr,size)).toString();count+=size;
      }
      view().setUint32(written,count,true); return 0;
    }
  };
  instance = new WebAssembly.Instance(module_, {env, wasi_snapshot_preview1:wasi});
  instance.exports.chipInit();
  assert.equal(uart.baud,115200); assert.equal(uart.rx,pins.get('RX')); assert.equal(uart.tx,pins.get('TX'));
  return {
    sent, get log() {return log;},
    tick(t) { clock=t;call(timer.callback,timer.data); },
    rx(text) { for(const byte of Buffer.from(text)) call(uart.callback,uart.data,byte); },
    levels(text) {for(let i=0;i<4;i++)values.set(pins.get(`CH${i+1}`),Number(text[i]));},
    press(name) {const pin=pins.get(name), w=watches.get(pin);call(w.callback,w.data,pin,0);}
  };
}

const s=instrument();s.press('RUN');s.tick(0);assert.deepEqual(s.sent,[]);
s.rx('READY 0000\n');s.press('RUN');
// Handwritten protocol oracle, does not load firmware or C instrument source.
const oracle=[
 [0,'GET\n','STATE 0000','0000'],[500,'SET 1 1\n','OK 1000','1000'],
 [1000,'SET 4 1\n','OK 1001','1001'],[1500,'SET 5 1\n','ERR 1001','1001'],
 [2000,'ALL 0\n','OK 0000','0000'],[2500,'SET 2 1\n','OK 0100','0100'],
 [3000,'GET\n','STATE 0100','0100'],[8000,'GET\n','STATE 0000','0000']
];
for(const [t,command,response,gpio] of oracle) {
  if(t===8000){s.levels('0000');s.rx('TIMEOUT 0000\n');}
  s.tick(t);assert.equal(s.sent.at(-1),command);s.levels(gpio);s.rx(response+'\r\n');
}
assert.match(s.log,/COMPLETE: 8\/8/);assert.doesNotMatch(s.log,/FIXTURE FAIL/);
for(const [button,command] of [['SET1','SET 1 1\n'],['SET2','SET 2 1\n'],['SET3','SET 3 1\n'],['SET4','SET 4 1\n'],['CLEAR','ALL 0\n'],['QUERY','GET\n']]) {
  s.press(button);assert.equal(s.sent.at(-1),command);
}
for(const fault of ['missing','response','gpio','overflow']) {
  const f=instrument();f.rx('READY 0000\n');f.press('RUN');f.tick(0);
  if(fault==='missing')f.tick(401);
  if(fault==='response')f.rx('STATE 1000\n');
  if(fault==='gpio'){f.levels('1000');f.rx('STATE 0000\n');}
  if(fault==='overflow')f.rx('x'.repeat(150)+'\n');
  assert.match(f.log,/FIXTURE FAIL/);assert.doesNotMatch(f.log,/COMPLETE/);
}
console.log(JSON.stringify({status:'passed',runtime:'Node WebAssembly with mock Wokwi API (NOT Wokwi simulation)',
  positive_vectors:8,manual_controls:6,negative_cases:['not_ready','missing_response','wrong_response','wrong_gpio','overlong_response'],
  reset:'fresh instance has no received READY or run state',user_acceptance:'pending'}));
