"""Build target-PCB checks and a PCB-netlist-derived digital test bench.

This does not claim Wokwi can import or physically simulate a PCB. It executes
the actual PCB/CAM checks first and leaves new user/runtime observations pending.
"""
from copy import deepcopy
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT))
from codesign_agent.pcb_test import run
from codesign_agent.production import read_json, write_json


def bind_revision(artifacts, build, source, output, candidate, add):
    from codesign_agent.logic_image import merge
    from codesign_agent.logic_firmware import logic_header
    from codesign_agent.native_revision import tree_hashes, MODEL
    from codesign_agent.production import need, sha
    report = read_json(artifacts/'revision-report.json')
    design = read_json(artifacts/'input.json')
    need(report['status'] == 'board_revised' and report['checks']['original_unchanged'] is True
         and report['project_sha256'] == tree_hashes(artifacts/'project'),
         'Need a complete, unchanged native PCB revision')
    netlist = read_json(artifacts/'exports/netlist.enet')
    header, outputs, _ = logic_header(design, model=MODEL, reference='logic4_reference',
        baseline=read_json(artifacts/'baseline.json'), exported=netlist)
    need((source/'src/board_config.h').read_text(encoding='utf-8') == header, 'Stale firmware source header')
    environment = read_json(build/'build-environment.json')
    need(environment['build_exit_code'] == 0 and environment['build_source_bytes_unchanged'] is True,
         'Target firmware build did not complete')
    for key in ('bootloader.bin','partitions.bin','firmware.bin','firmware.elf','sdkconfig.resolved.txt'):
        need(sha(build/'compiled'/key) == environment['output_files_sha256'][key], 'Build output changed: '+key)
    image, details = merge(build/'compiled', outputs)
    (output/'firmware-merged.bin').write_bytes(image)
    write_json(output/'merge-map.json', details)
    hashes = read_json(build/'build-source-hashes.json')
    add('design', artifacts/'input.json', 'design.json', 'design')
    add('firmware', output/'firmware-merged.bin', 'firmware-merged.bin', 'firmware')
    add('elf', build/'compiled/firmware.elf', 'firmware.elf')
    add('merge_map', output/'merge-map.json', 'merge-map.json')
    add('build_log', build/'target-build.txt', 'target-build.txt', 'firmware_build')
    add('source_hashes', build/'build-source-hashes.json', 'build-source-hashes.json')
    add('sdkconfig', build/'compiled/sdkconfig.resolved.txt', 'sdkconfig.resolved.txt')
    add('native_bom', artifacts/'pcb/release/bom.tsv', 'hardware/bom-native.tsv')
    add('revision', artifacts/'revision-report.json', 'hardware/revision-report.json')
    add('baseline', artifacts/'baseline.json', 'hardware/baseline.json')
    add('schematic', artifacts/'exports/schematic.png', 'hardware/schematic.png')
    add('placement', artifacts/'pcb/release/placement.tsv', 'hardware/placement.tsv')
    included = set()
    for row in list(candidate['files']):
        name = row['name']
        if name.startswith('hardware/jlc-project/'):
            add(row['id'], artifacts/'project'/name.removeprefix('hardware/jlc-project/'), name, row['role'])
        if name.startswith('firmware-source/'):
            relative = name.removeprefix('firmware-source/')
            if relative != 'sync_contract.py':
                need(sha(source/relative) == hashes[relative], 'Built source differs: '+relative)
                included.add(relative)
            add(row['id'], source/relative, name, row['role'])
    need(included == set(hashes), 'Source list differs from the built files')
    candidate['revision'] = 'mixed-controller-pcb-' + details['version']
    return HERE.parents[1]/'native-revision/acceptance.md'


def make(artifacts, output, *, build=None, source=None):
    artifacts=artifacts.resolve();output=output.resolve();output.mkdir(parents=True,exist_ok=False)
    previous=HERE.parent/'simulation/ready'
    candidate=deepcopy(read_json(previous/'session.json')['candidate'])
    for row in candidate['files']: row['path']=str((previous/row['path']).resolve())
    files={row['id']:row for row in candidate['files']}
    def add(id_,path,name,role='additional'):
        row={'id':id_,'role':role,'name':name,'path':str(path.resolve()),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        if id_ in files: candidate['files'].remove(files[id_])
        candidate['files'].append(row); files[id_]=row
    if (source is None) != (build is None):
        raise ValueError('Revised board requires both its build and sources')
    revised = build is not None
    instructions = bind_revision(artifacts, build, source, output, candidate, add) if revised else HERE/'README.md'
    native_id=next(r['id'] for r in candidate['files'] if r['name'].endswith('/pcb/PCB2.epcb2'))
    add(native_id,artifacts/('project' if revised else 'pcb/final-project')/'pcb/PCB2.epcb2',files[native_id]['name'])
    add('netlist',artifacts/'pcb/release/netlist.enet','netlist.enet','schematic_netlist')
    add('pin_reference',artifacts/('exports' if revised else 'generated/exports')/'netlist.enet','board-test/source-schematic.enet')
    add('pcb_readback',artifacts/'pcb/final-readback.json','board-test/final-readback.json')
    add('pcb_fabrication',artifacts/'pcb/release/fabrication.zip','board-test/fabrication.zip')
    add('pcb_gerber',artifacts/'pcb/release/gerber.zip','board-test/gerber.zip')
    bindings={'pcb_native':native_id,'pcb_readback':'pcb_readback','pcb_netlist':'netlist',
              'fabrication':'pcb_fabrication','gerber':'pcb_gerber'}
    manifest={'pcb_test_version':'0.1','profile':'mixed-controller-4.1.126',
              'files':[{'role':role,'path':files[id_]['path'],'sha256':files[id_]['sha256']} for role,id_ in bindings.items()]}
    write_json(output/'pcb-test-manifest.json',manifest)
    report=run(manifest,output,output/'pcb-check')
    add('pcb_test_report',output/'pcb-check/pcb-test-report.json','board-test/pcb-test-report.json')
    add('pcb_test_readme',output/'pcb-check/pcb-test-report.md','board-test/pcb-test-report.md')
    add('pcb_view',output/'pcb-check/target-pcb.svg','board-test/target-pcb.svg')
    if (output/'pcb-check/target-pcb.png').is_file():
        add('pcb_view_png',output/'pcb-check/target-pcb.png','board-test/target-pcb.png')
    add('instructions',instructions,'README.md')
    diagram=read_json(Path(files['diagram']['path']))
    diagram['author']='JLCEDA target PCB test bench; MCU devkit is an execution carrier'
    for part in diagram['parts']:
        if part['id']=='esp': part['attrs']['label']='U1 execution carrier (not the PCB)'
        if part['id'].startswith('led'):
            part['attrs']['label']='J2.'+part['id'][-1]+' digital test probe'
    # Existing LED/button circuitry belongs to the external test fixture. The
    # target-board resistor network below is compiled from actual PCB terminals.
    fixture_connections=[r for r in diagram['connections'] if r[0].startswith(('btn','r','led'))
                         or r[1].startswith(('btn','r','led'))]
    terminal_map={
        'U1.1':'esp:GND.1','U1.2':'esp:3V3.1','U1.3':'esp:RST','U1.4':'esp:4',
        'U1.5':'esp:5','U1.6':'esp:6','U1.7':'esp:7','U1.27':'esp:0',
        'U1.36':'esp:RX','U1.37':'esp:TX','U1.40':'esp:GND.1','U1.41':'esp:GND.1',
        'J1.1':'esp:3V3.1','J1.2':'esp:GND.1','J1.3':'esp:RST','J1.4':'esp:0',
        'J3.1':'esp:3V3.1','J3.2':'esp:GND.1','J3.3':'fixture:RX','J3.4':'fixture:TX'}
    for i in range(1,5): terminal_map['J2.'+str(i)]='fixture:CH'+str(i)
    modeled={}
    for i in range(1,7):
        ref='R'+str(i);pid='pcb_'+ref;modeled[ref]=pid
        diagram['parts'].append({'id':pid,'type':'wokwi-resistor','top':-160+(i//4)*70,
                                 'left':120+(i%4)*140,'attrs':{'value':'10000'}})
        for pin in ('1','2'): terminal_map[ref+'.'+pin]=pid+':'+pin
    for ref in ('C1','C2','C3'):
        for pin in ('1','2'): terminal_map[ref+'.'+pin]=None
    # Resolve each external channel through its actual PCB net. The fixture
    # LED must follow J2, not the GPIO number in a previous demonstration.
    design = read_json(Path(files['design']['path']))
    signals = {b['symbol']: b for b in design['interface_bindings']}
    nets = report['native_consistency']['networks']
    for i in range(1,5):
        symbol = f'OUTPUT_{i}'
        net = signals[symbol]['net'].upper()
        if f'J2.{i}' not in nets[net]:
            raise ValueError('Wrong physical output contact')
        pin, = [p for p in nets[net] if p.startswith('U1.')]
        endpoint = terminal_map[pin]
        row = next(r for r in candidate['mappings'] if r['symbol'] == symbol)
        row.update(controller_pin=signals[symbol]['controller_pin'], eda_pin=pin.split('.')[1],
                   eda_net=net, endpoint=endpoint, peers=[f'fixture:CH{i}'])
        led, = [wire for wire in fixture_connections if wire[1] == f'r{i}:1']
        led[0] = endpoint
    connections=list(fixture_connections)
    for name,terminals in report['native_consistency']['networks'].items():
        endpoints=list(dict.fromkeys(terminal_map[p] for p in terminals if terminal_map[p] is not None))
        for endpoint in endpoints[1:]: connections.append([endpoints[0],endpoint,'black' if name=='GND' else 'green',[]])
    connections.append(['esp:TX','$serialMonitor:RX','',[]])
    diagram['connections']=connections
    write_json(output/'diagram.json',diagram)
    add('diagram',output/'diagram.json','diagram.json','diagram')
    write_json(output/'pcb-to-simulation.json',{'source_pcb_sha256':files[native_id]['sha256'],
        'source_netlist_sha256':files['netlist']['sha256'],'terminal_map':terminal_map,
        'note':'Compiled from actual PCB pad networks. Null capacitors are unmodeled; MCU runs in an explicit Wokwi carrier. Static board image is not a physical simulation.'})
    add('pcb_mapping',output/'pcb-to-simulation.json','board-test/pcb-to-simulation.json')
    portable_manifest=deepcopy(manifest)
    for row in portable_manifest['files']:
        row['path']='../'+files[bindings[row['role']]]['name']
    write_json(output/'portable-pcb-test-manifest.json',portable_manifest)
    add('pcb_test_manifest',output/'portable-pcb-test-manifest.json','board-test/pcb-test-manifest.json')
    for row in candidate['coverage']:
        ref=row['designators'][0]
        if ref in modeled:
            row.update(kind='native',parts=[modeled[ref]],limitations='Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification')
        elif ref in ('J1','J3'):
            row.update(kind='behavioral_substitute',parts=['esp','fixture'],limitations='Ideal aliases of actual PCB connector pins; no mechanical/contact model')
        elif ref=='U1':
            row.update(kind='behavioral_substitute',limitations='Actual N8R8 firmware executed by Wokwi S3 carrier; carrier USB/regulator are not target PCB components')
    candidate.update(simulation_version='0.2',revision=candidate['revision'] if revised else 'mixed-controller-target-pcb-0.2',
        reason='Test the JLCEDA-generated PCB: native pads/copper checks plus PCB-derived digital bench; full board physical simulation unavailable',
        pcb_test={'report_file':'pcb_test_report','source_files':bindings,'terminal_map':terminal_map,
                  'modeled_resistors':modeled,'pin_reference':'pin_reference'})
    candidate['scenarios'].insert(0,{'id':'target_pcb','title':'核对实际目标PCB及接插件',
        'steps':'先打开board-test/target-pcb.svg与pcb-test-report.md，核对目标板、J1供电/复位、J2四路、J3串口；确认这是要测试的嘉立创PCB版本。',
        'expected':f"13器件、79焊盘、{report['native_consistency']['copper_tracks']}铜线段、58过孔；10网/50有网接触点/70孔检查通过。此结果是文件/铜连接检查，不代表整板物理仿真或实板通过。",
        'coverage_ids':['controller','output_header']})
    for scenario in candidate['scenarios'][1:]:
        scenario['steps']='本目标PCB的数字测试台：J3发送UART命令、J2.1～4观察输出。'+scenario['steps']
    write_json(output/'candidate.json',candidate)
    return {'candidate':str(output/'candidate.json'),'pcb_checks':report['status'],
            'digital_runtime':'not_run_for_new_target_bench','user':'pending',
            'whole_board_physical_simulation':'not_available_in_wokwi'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--build',type=Path,help='Revised N8R8 build evidence, paired with --source')
    p.add_argument('--source',type=Path,help='Revised firmware source directory')
    args=p.parse_args()
    print(json.dumps(make(args.artifacts,args.output,build=args.build,source=args.source),ensure_ascii=False))
