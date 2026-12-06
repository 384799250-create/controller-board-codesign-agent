"""Prepare this exact historical case; no firmware rebuild or public upload.

Run from the repository, or supply --artifacts pointing at its archived case.
The general simulation command consumes the generated candidate, not this case's
assumptions. Source artifacts and source firmware are never modified.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, required=True, help='Archived 2026-12-06-mixed-controller directory')
    parser.add_argument('--output', type=Path, required=True, help='New staging directory')
    args = parser.parse_args()
    artifacts = args.artifacts.resolve(); out = args.output.resolve()
    if out.exists(): raise ValueError('Output exists')
    app = artifacts / 'compiled/firmware.bin'
    if hashlib.sha256(app.read_bytes()).hexdigest() != 'b62cef47e0484ab28136852316df3a42278f5dc0413e168391083406335d13df':
        raise ValueError('Historical firmware differs; this case must be reviewed')
    subprocess.run([sys.executable, str(HERE.parent / 'firmware/sync_contract.py'),
                    '--hardware-output', str(artifacts / 'generated'),
                    '--sdkconfig', str(artifacts / 'compiled/sdkconfig.resolved.txt')], check=True)
    original = json.loads((artifacts / 'build-source-hashes.json').read_text(encoding='utf-8'))
    for name, digest in original.items():
        path = HERE.parent / 'firmware' / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Archived build source changed: ' + name)
    out.mkdir(parents=True)
    # Merge exact flash offsets, leaving source image headers/settings unchanged.
    image = bytearray(b'\xff' * (0x10000 + app.stat().st_size))
    offsets = {'bootloader.bin': 0, 'partitions.bin': 0x8000, 'firmware.bin': 0x10000}
    for name, offset in offsets.items():
        raw = (artifacts / 'compiled' / name).read_bytes(); image[offset:offset+len(raw)] = raw
    (out / 'firmware-merged.bin').write_bytes(image)
    write(out / 'merge-map.json', {'method': 'byte-preserving merge, gaps 0xff', 'offsets': offsets,
        'flash_bytes': 8388608, 'rom_header': 'DIO 80MHz (unaltered)', 'runtime': 'QIO 80MHz; octal 8MiB PSRAM',
        'source_app_sha256': hashlib.sha256(app.read_bytes()).hexdigest()})
    parts = [{'id': 'esp', 'type': 'board-esp32-s3-devkitc-1', 'top': 0, 'left': 0,
              'attrs': {'flashSize': '8', 'psramSize': '8', 'psramType': 'octal'}},
             {'id': 'fixture', 'type': 'chip-uart-fixture', 'top': 0, 'left': 360, 'attrs': {}}]
    connections = [['esp:TX', 'fixture:RX', 'green', []], ['fixture:TX', 'esp:RX', 'blue', []],
                   ['esp:GND.1', 'fixture:GND', 'black', []], ['esp:TX', '$serialMonitor:RX', '', []]]
    # No serialMonitor TX: a second UART transmitter would contend with fixture TX.
    for i, gpio in enumerate([4, 5, 6, 7], 1):
        parts += [{'id': f'led{i}', 'type': 'wokwi-led', 'top': 20+i*55, 'left': 240,
                   'attrs': {'color': 'green', 'label': f'OUT{i} (indicator only)'}},
                  {'id': f'r{i}', 'type': 'wokwi-resistor', 'top': 20+i*55, 'left': 180,
                   'attrs': {'value': '1000'}}]
        connections += [[f'esp:{gpio}', f'fixture:CH{i}', 'green', []],
                        [f'esp:{gpio}', f'r{i}:1', 'green', []], [f'r{i}:2', f'led{i}:A', 'green', []],
                        [f'led{i}:C', 'esp:GND.1', 'black', []]]
    for i, name in enumerate(['SET1','SET2','SET3','SET4','CLEAR','QUERY','RUN']):
        parts.append({'id': f'btn{i}', 'type': 'wokwi-pushbutton', 'top': 350+(i//4)*70, 'left': (i%4)*130,
                      'attrs': {'label': name, 'color': 'blue' if name == 'RUN' else 'green', 'bounce': '0'}})
        connections += [[f'btn{i}:1.l', f'fixture:{name}', 'orange', []],
                        [f'btn{i}:2.l', 'esp:GND.1', 'black', []]]
    write(out / 'diagram.json', {'version': 1, 'author': 'controller-board-codesign', 'editor': 'wokwi',
                                'parts': parts, 'connections': connections})
    (out / 'wokwi.toml').write_text('[wokwi]\nversion = 1\nfirmware = "firmware-merged.bin"\nelf = "firmware.elf"\n\n'
        '[[chip]]\nname = "uart-fixture"\nbinary = "uart-fixture.chip.wasm"\n', encoding='utf-8')
    files = []
    def add(id_, role, path, name=None):
        files.append({'id': id_, 'role': role, 'name': name or path.name, 'path': str(path.resolve()),
                      'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    add('design', 'design', HERE.parent / 'design.json')
    add('netlist', 'schematic_netlist', artifacts / 'generated/exports/netlist.enet')
    native_project = artifacts / 'pcb/final-project'
    for p in sorted(native_project.rglob('*')):
        if p.is_file():
            add('eda_' + str(len(files)), 'jlc_project' if p.suffix == '.eprj3' else 'additional', p,
                'hardware/jlc-project/' + p.relative_to(native_project).as_posix())
    add('native_bom', 'additional', artifacts / 'pcb/release/bom.tsv', 'hardware/bom-native.tsv')
    add('firmware', 'firmware', out / 'firmware-merged.bin')
    add('elf', 'additional', artifacts / 'compiled/firmware.elf')
    add('build_log', 'firmware_build', artifacts / 'commands/04-target-build.stdout.txt')
    add('source_hashes', 'additional', artifacts / 'build-source-hashes.json')
    add('merge_map', 'additional', out / 'merge-map.json')
    add('sdkconfig', 'additional', artifacts / 'compiled/sdkconfig.resolved.txt')
    add('diagram', 'diagram', out / 'diagram.json')
    add('config', 'wokwi_config', out / 'wokwi.toml')
    for id_, name in [('model_source','uart-fixture.chip.c'), ('model_binary','uart-fixture.chip.wasm'),
                      ('model_definition','uart-fixture.chip.json'), ('model_contract','model-contract.md'),
                      ('model_test','test-model.cjs'), ('api_header','wokwi-api.h'),
                      ('api_license','wokwi-api-LICENSE.txt'), ('api_provenance','api-provenance.json'),
                      ('model_build','model-build.json'), ('instructions','README.md')]:
        add(id_, 'additional', HERE / name)
    # Only the source set actually bound to the archived build. A local SDK
    # may have left sdkconfig.<env> or other generated files beside the sources.
    for name in sorted(set(original) | {'sync_contract.py'}):
        add('source_' + str(len(files)), 'additional', HERE.parent / 'firmware' / name, 'firmware-source/' + name)
    design = json.loads((HERE.parent / 'design.json').read_text(encoding='utf-8'))
    coverage = []
    for component in design['components']:
        id_ = component['id']
        if id_ == 'controller':
            kind, mapped, limits = 'native', ['esp'], 'ESP32-S3 CPU/UART/GPIO/Flash/PSRAM; devkit model, not exact module, RF or power/thermal validation'
        elif id_ == 'output_header':
            kind, mapped, limits = 'behavioral_substitute', ['fixture'], 'Input-only probes/indicators replace external high-impedance observations; no connector mechanics/load model'
        else:
            kind, mapped, limits = 'uncovered', [], 'Physical 10k pulldown tolerance/reset/power-off behavior not modeled; requires hardware measurement'
        designator = 'U1' if id_ == 'controller' else 'J2' if id_ == 'output_header' else 'R' + str(int(id_[-1]) + 2)
        coverage.append({'id': id_, 'kind': kind, 'designators':[designator], 'parts': mapped, 'limitations': limits})
    for ref in ['C1','C2','C3','R1','R2','J1','J3']:
        coverage.append({'id':'support_'+ref, 'kind':'uncovered', 'designators':[ref], 'parts':[],
            'limitations':'Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification'})
    scenarios = [
      {'id':'manual','title':'手动四路与清零','steps':'重新启动仿真，待READY 0000；依次按SET1～SET4并按QUERY，再按CLEAR。',
       'expected':'四灯依次亮，回复OK 1000/1100/1110/1111；STATE 1111；CLEAR后OK 0000/四灯灭。每次动作间隔小于5秒。','coverage_ids':['controller','output_header']},
      {'id':'timeout','title':'失联自动清零','steps':'按CLEAR，按SET2，等待超过5秒（仿真时间），再按QUERY。',
       'expected':'先OK 0100，第2灯亮；随后TIMEOUT 0000/灯灭；QUERY为STATE 0000。','coverage_ids':['controller','output_header']},
      {'id':'vectors','title':'独立UART/GPIO向量','steps':'重新启动仿真，待READY 0000，点击RUN；等待超过8秒仿真时间，查看Chips Console。',
       'expected':'8条FIXTURE PASS并出现FIXTURE COMPLETE: 8/8；非法SET 5返回ERR 1001；GPIO读数与响应一致。Agent执行不代替用户反馈。','coverage_ids':['controller','output_header']}
    ]
    candidate = {'simulation_version':'0.1','project_id':'mixed_ctrl','revision':'mixed-controller-wokwi-0.1',
      'applicability':'interactive','reason':'Supplementary digital behavior acceptance before PCB finalization; JLCEDA remains the native hardware deliverable',
      'files':files,'target':{'part':'esp','type':'board-esp32-s3-devkitc-1','hardware_model':'ESP32-S3-WROOM-1-N8R8',
        'designator':'U1','pin_map':{**{f'GPIO{n}':str(n) for n in [4,5,6,7]}, 'GPIO43':'TX', 'GPIO44':'RX'},
        'eda_pin_names':{**{f'GPIO{n}':f'IO{n}' for n in [4,5,6,7]}, 'GPIO43':'TXD0', 'GPIO44':'RXD0'},
        'limitations':'Development-board behavioral carrier, not exact module or PCB simulation'},
      'mappings':[{'symbol':f'OUTPUT_{i}','controller_pin':f'gpio_{gpio}','eda_pin':str(gpio),'eda_net':f'OUT_{i}',
        'endpoint':f'esp:{gpio}','peers':[f'fixture:CH{i}']} for i,gpio in enumerate([4,5,6,7],1)],
      'auxiliary_mappings':[
        {'gpio_fact':'uart_tx_gpio','eda_pin':'37','eda_net':'UART_TX','endpoint':'esp:TX','peers':['fixture:RX']},
        {'gpio_fact':'uart_rx_gpio','eda_pin':'36','eda_net':'UART_RX','endpoint':'esp:RX','peers':['fixture:TX']}],
      'coverage':coverage,'models':[{'id':'uart_instrument','protocol':'UART','role':'test_instrument','parts':['fixture'],
        'source':'model_source','binary':'model_binary','definition':'model_definition','contract':'model_contract','independent_test':'model_test'}],
      'scenarios':scenarios}
    write(out / 'candidate.json', candidate)
    print(json.dumps({'candidate':str(out / 'candidate.json'),'source_firmware_unchanged':True,'user':'pending'}))


if __name__ == '__main__': main()
