"""Version-bound Wokwi delivery and separate agent/user observation records.

The host supplies engineering mappings and genuine observations. This module
checks their consistency and bytes; it does not authenticate people or run Wokwi.
"""
from copy import deepcopy
from datetime import datetime
import hashlib
from pathlib import Path
import shutil

from .production import dump, fields, file_path, identifier, need, read_json, sha, string, write_json
from .spec import interface_bindings, validate
from .interfaces import s3_uart, verify_uart_export

LIMITS = [
    'Hardware delivery remains a native editable JLCEDA project for the JLC competition; Wokwi is supplementary acceptance.',
    'Checks declared mappings, hashes and observations, not source authenticity or arbitrary device compatibility.',
    'Simulation does not approve electrical, thermal, RF, PCB, factory or physical-board results.',
    'Only the supplied revision is checked; changed design, firmware, model or scenarios require a new package and observations.',
]


def fingerprint(candidate):
    value = deepcopy(candidate)
    for row in value['files']:
        row.pop('path')
    value['files'].sort(key=lambda row: row['id'])
    return hashlib.sha256(dump(value)).hexdigest()


def _rows(rows, at):
    need(isinstance(rows, list), at + ' must be a list')
    result = {}
    for row in rows:
        need(isinstance(row, dict), at + ' entry must be an object')
        identifier(row.get('id'), at)
        need(row['id'].casefold() not in {k.casefold() for k in result}, 'Duplicate ' + at)
        result[row['id']] = row
    return result


def _config(text):
    """Read the deliberately small, auditable Wokwi configuration subset we ship.

    Keeps Python 3.10 support without a TOML dependency. Other Wokwi settings
    require an adapter extension rather than silently ignoring file references.
    """
    result = {'wokwi': {}, 'chips': []}; section = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'): continue
        if line == '[wokwi]':
            need(section is None, 'Duplicate/out-of-order wokwi config table')
            section = result['wokwi']; continue
        if line == '[[chip]]':
            section = {}; result['chips'].append(section); continue
        need(section is not None and '=' in line, 'Unsupported Wokwi config syntax')
        key, value = [s.strip() for s in line.split('=', 1)]
        allowed = ('version', 'firmware', 'elf') if section is result['wokwi'] else ('name', 'binary')
        need(key in allowed and key not in section, 'Unsupported/duplicate Wokwi setting: ' + key)
        if key == 'version':
            need(value == '1', 'Wokwi config version must be 1'); section[key] = 1
        else:
            need(len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'", 'Use a quoted Wokwi path')
            value = value[1:-1]
            need(value and not any(c in value for c in '\\"\''), 'Use simple portable Wokwi paths')
            section[key] = value
    need(set(result['wokwi']) in ({'version','firmware'}, {'version','firmware','elf'}), 'Incomplete Wokwi config')
    return result


def inspect(candidate, base, external=False):
    version = candidate.get('simulation_version')
    fields(candidate, ['simulation_version', 'project_id', 'revision', 'applicability', 'reason',
                       'files', 'target', 'mappings', 'auxiliary_mappings', 'coverage', 'models', 'scenarios']
           + (['pcb_test'] if version == '0.2' else []), 'simulation candidate')
    need(version in ('0.1','0.2'), 'Unsupported simulation version')
    identifier(candidate['project_id'], 'project_id'); string(candidate['revision'], 'revision')
    need(candidate['applicability'] in ('interactive', 'not_applicable'), 'Invalid applicability')
    string(candidate['reason'], 'applicability reason')
    files = _rows(candidate['files'], 'file')
    paths = {}; names = set()
    for key, row in files.items():
        fields(row, ['id', 'role', 'name', 'path', 'sha256'], 'file')
        string(row['role'], 'file role'); string(row['name'], 'file name')
        name = row['name']
        need('\\' not in name and ':' not in name and not Path(name).is_absolute()
             and '..' not in Path(name).parts and name not in ('.', '')
             and Path(name).as_posix() == name, 'Unsafe project file name')
        need(name.casefold() not in names, 'Case-colliding project file name'); names.add(name.casefold())
        path = file_path(base, row['path'], external)
        need(sha(path) == row['sha256'], 'File bytes changed: ' + key)
        paths[key] = path
    def role(name):
        keys = [k for k, row in files.items() if row['role'] == name]
        need(len(keys) == 1, 'Exactly one file required for role: ' + name)
        return paths[keys[0]]
    design = read_json(role('design'))
    need(validate(design)['status'] == 'spec_checks_passed', 'Design specification is not valid')
    need(design['project']['id'] == candidate['project_id'], 'Design project ID differs')
    _rows(candidate['scenarios'], 'scenario'); _rows(candidate['models'], 'model')
    if "expansion" in design and candidate['applicability'] == "interactive":
        from .devkit_sim import inspect as inspect_expansion
        need(version=="0.2", "Expansion simulation requires its actual PCB")
        return inspect_expansion(candidate,design,paths,snapshot=None if external else base)
    if candidate['applicability'] == 'not_applicable':
        need(not candidate['scenarios'] and not candidate['mappings'] and not candidate['auxiliary_mappings'] and not candidate['models'],
             'Non-applicable package cannot claim interactive results')
        need(candidate['target'] is None and not candidate['coverage'], 'Non-applicable target must be null')
        return paths
    role('firmware'); role('firmware_build'); role('diagram'); role('wokwi_config'); role('jlc_project')
    netlist = read_json(role('schematic_netlist'))
    if version == '0.2':
        binding = candidate['pcb_test']
        fields(binding, ['report_file','source_files','terminal_map','modeled_resistors','pin_reference'], 'target PCB binding')
        need(binding['report_file'] in files, 'Missing target PCB validation report')
        report = read_json(paths[binding['report_file']])
        need(report.get('profile') == 'mixed-controller-4.1.126', 'Unsupported target PCB profile')
        need(report['status'] == 'pcb_connectivity_checks_passed', 'Target PCB checks did not pass')
        need(set(binding['source_files']) == {'pcb_native','pcb_readback','pcb_netlist','fabrication','gerber'},
             'Target PCB acceptance requires actual native board and CAM inputs')
        for key, id_ in binding['source_files'].items():
            need(id_ in files and report['source_files_sha256'][key] == files[id_]['sha256'], 'Stale PCB verification source: ' + key)
        need(paths[binding['source_files']['pcb_netlist']] == role('schematic_netlist'), 'Simulation is using a different PCB netlist')
        need(binding['pin_reference'] in files, 'Actual PCB pin aliases need the source schematic netlist')
        pin_reference = read_json(paths[binding['pin_reference']])
        from .pcb_test import decode_native, native_consistency
        current = native_consistency(decode_native(paths[binding['source_files']['pcb_native']]),
                     read_json(paths[binding['source_files']['pcb_readback']]), netlist)
        need(current == report['native_consistency'], 'Target PCB changed since verification')
        need(report['cam_connectivity']['status'] == 'passed'
             and report['cam_connectivity']['connected_contacts'] == current['connected_contacts']
             and report['cam_connectivity']['nets'] == len(current['networks']), 'PCB copper evidence is incomplete')
    target = candidate['target']
    fields(target, ['part', 'type', 'hardware_model', 'designator', 'pin_map', 'eda_pin_names', 'limitations'], 'target')
    for key in ('part', 'type', 'hardware_model', 'limitations'): string(target[key], key)
    facts = {r['id']: r['value'] for r in design['facts']}
    controller = next(r for r in design['components'] if r['role'] == 'controller')
    need(facts[controller['model_fact']] == target['hardware_model'], 'Target silently replaces controller')
    eda_controller = [c for c in netlist['components'].values() if c['props']['Designator'] == target['designator']]
    need(len(eda_controller) == 1 and eda_controller[0]['props']['Manufacturer Part'] == target['hardware_model'],
         'JLCEDA netlist controller identity differs')
    def pad_matches(pad,hardware_pin):
        expected_name=target['eda_pin_names'].get(hardware_pin)
        if pad['name'] == expected_name: return True
        if version != '0.2' or pad['name'] != '': return False
        sources=[c for c in pin_reference['components'].values() if c['props']['Designator']==target['designator']]
        need(len(sources)==1 and sources[0]['props']['Device']==eda_controller[0]['props']['Device'],
             'PCB/source schematic controller identity differs')
        matches=[p for p in sources[0]['pinInfoMap'].values() if p['number']==pad['number']]
        return len(matches)==1 and matches[0]['name']==expected_name and matches[0]['net']==pad['net']
    diagram = read_json(role('diagram'))
    parts = _rows(diagram['parts'], 'diagram part')
    need(target['part'] in parts and parts[target['part']]['type'] == target['type'], 'Wrong simulated MCU part')
    need(isinstance(target['pin_map'], dict) and target['pin_map'], 'Explicit hardware-to-simulator pin map required')
    config = _config(role('wokwi_config').read_text(encoding='utf-8-sig'))
    by_name = {row['name']: paths[row['id']] for row in files.values()}
    need(by_name.get(config['wokwi']['firmware']) == role('firmware'), 'Wokwi loads a different firmware file')
    if 'elf' in config['wokwi']:
        need(config['wokwi']['elf'] in by_name, 'Wokwi ELF must be included and hashed')
    links = {}
    # Net connectivity, including indirect connections through named pins.
    def root(p):
        links.setdefault(p, p)
        if links[p] != p: links[p] = root(links[p])
        return links[p]
    for connection in diagram['connections']:
        a, b = connection[:2]
        need(isinstance(a, str) and isinstance(b, str), 'Invalid diagram connection')
        links[root(a)] = root(b)
    if version == '0.2':
        terminal_map = candidate['pcb_test']['terminal_map']
        native_nets = report['native_consistency']['networks']
        need(set(terminal_map) == {p for pins_ in native_nets.values() for p in pins_}, 'Every actual PCB terminal needs a simulation mapping or explicit null')
        roots = {}
        for name, terminals in native_nets.items():
            endpoints = [terminal_map[p] for p in terminals if terminal_map[p] is not None]
            need(endpoints and all(p.split(':')[0] in parts for p in endpoints), 'Unknown PCB simulation endpoint')
            values_ = {root(p) for p in endpoints}
            need(len(values_) == 1, 'PCB-derived simulation has an open net: ' + name)
            roots[name] = next(iter(values_))
        need(len(set(roots.values())) == len(roots), 'PCB-derived simulation shorts different PCB networks')
        components = {c['props']['Designator']:c for c in netlist['components'].values()}
        need(set(candidate['pcb_test']['modeled_resistors']) == {r for r in components if r.startswith('R')}, 'Actual PCB resistors cannot be omitted')
        for ref, part in candidate['pcb_test']['modeled_resistors'].items():
            need(part in parts and parts[part]['type'] == 'wokwi-resistor'
                 and parts[part]['attrs']['value'] == '10000' and components[ref]['props']['Value'] == '10kΩ',
                 'Actual resistor/model value differs: ' + ref)
            for pin in ('1','2'):
                need(terminal_map[ref+'.'+pin] == part+':'+pin, 'PCB resistor pin mapping changed')
    pins = {r['id']: r for r in design['pins']}
    expected = {r['symbol']: r for r in interface_bindings(design)}
    mappings = candidate['mappings']
    need(isinstance(mappings, list) and len(mappings) == len(expected), 'Missing/extra interface mapping')
    seen = set()
    for row in mappings:
        fields(row, ['symbol', 'controller_pin', 'eda_pin', 'eda_net', 'endpoint', 'peers'], 'mapping')
        symbol = row['symbol']
        need(symbol in expected and symbol not in seen, 'Unknown/duplicate mapped symbol'); seen.add(symbol)
        binding = expected[symbol]
        need(row['controller_pin'] == binding['controller_pin'], 'Stale controller pin binding')
        hardware_pin = pins[binding['controller_pin']]['name']
        pad = [p for p in eda_controller[0]['pinInfoMap'].values() if p['number'] == row['eda_pin']]
        need(len(pad) == 1 and pad[0]['net'] == row['eda_net']
             and pad_matches(pad[0],hardware_pin), 'JLCEDA netlist pin/net differs from contract')
        need(hardware_pin in target['pin_map'], 'Hardware pin missing from target map')
        endpoint = target['part'] + ':' + target['pin_map'][hardware_pin]
        need(row['endpoint'] == endpoint, 'Mapped simulator pin differs from hardware map')
        if version == '0.2':
            need(terminal_map[target['designator']+'.'+row['eda_pin']]==endpoint,
                 'PCB physical pad is not mapped to the declared MCU endpoint')
        need(isinstance(row['peers'], list) and row['peers'], 'Mapping peers required')
        for peer in row['peers']:
            need(peer.split(':')[0] in parts and root(endpoint) == root(peer), 'Diagram is disconnected: ' + symbol)
    need(isinstance(candidate['auxiliary_mappings'], list), 'Auxiliary mappings must be a list')
    four_outputs = set(expected) == {'OUTPUT_1', 'OUTPUT_2', 'OUTPUT_3', 'OUTPUT_4'}
    has_uart = bool({'uart_tx_gpio', 'uart_rx_gpio', 'uart_baud'} & facts.keys()) or (
        four_outputs and any(m['protocol'] == 'UART' for m in candidate['models']))
    if has_uart and target['hardware_model'].startswith('ESP32-S3-WROOM-1-'):
        uart = s3_uart(design, required=True)
        verify_uart_export(uart, pin_reference if version == '0.2' else netlist)
        auxiliary = {r['gpio_fact']: r for r in candidate['auxiliary_mappings']}
        need(len(auxiliary) == len(candidate['auxiliary_mappings']), 'Duplicate auxiliary signal')
        for s in uart['signals']:
            mapped = auxiliary.get(s['gpio_fact'])
            need(mapped and mapped['eda_pin'] == s['module_pin'] and mapped['eda_net'] == s['net']
                 and target['eda_pin_names'].get('GPIO' + str(s['gpio'])) == s['alias'],
                 'Auxiliary JLCEDA/firmware UART mapping is missing or inconsistent')
    for row in candidate['auxiliary_mappings']:
        fields(row, ['gpio_fact', 'eda_pin', 'eda_net', 'endpoint', 'peers'], 'auxiliary mapping')
        need(row['gpio_fact'] in facts and type(facts[row['gpio_fact']]) is int, 'Missing GPIO fact')
        hardware_pin = 'GPIO' + str(facts[row['gpio_fact']])
        need(hardware_pin in target['pin_map'], 'Missing auxiliary simulator pin')
        endpoint = target['part'] + ':' + target['pin_map'][hardware_pin]
        pad = [p for p in eda_controller[0]['pinInfoMap'].values() if p['number'] == row['eda_pin']]
        need(row['endpoint'] == endpoint and len(pad) == 1 and pad[0]['net'] == row['eda_net']
             and pad_matches(pad[0],hardware_pin), 'Auxiliary JLCEDA/firmware GPIO mapping differs')
        if version == '0.2':
            need(terminal_map[target['designator']+'.'+row['eda_pin']]==endpoint,
                 'PCB auxiliary pad is not mapped to the declared MCU endpoint')
        need(row['peers'] and all(peer.split(':')[0] in parts and root(endpoint) == root(peer) for peer in row['peers']),
             'Auxiliary diagram is disconnected')
    if version == '0.2':
        from .logic_image import verify_merged
        from .interfaces import resolved_bindings
        need(four_outputs and has_uart and target['hardware_model'] == 'ESP32-S3-WROOM-1-N8R8',
             'Expected four outputs and UART on the mixed-controller PCB')
        signals = resolved_bindings(design)
        outputs = []
        for i in range(1, 5):
            symbol = f'OUTPUT_{i}'
            row = signals[symbol]
            need(row['net'] == f'out_{i}' and row['physical_pin'] in ('GPIO4','GPIO5','GPIO6','GPIO7'),
                 'Unexpected mixed-controller pin')
            outputs.append(int(row['physical_pin'][4:]))
            channel = f'fixture:CH{i}'
            need(terminal_map[f'J2.{i}'] == channel and root(channel) == root(f'r{i}:1')
                 and root(f'r{i}:2') == root(f'led{i}:A') and root(f'led{i}:C') == root('esp:GND.1'),
                 'Indicator or instrument channel is not on its physical J2 contact')
            mapping = next(m for m in mappings if m['symbol'] == symbol)
            need(mapping['eda_net'] == f'OUT_{i}' and mapping['peers'] == [channel],
                 'Output binding does not refer to the correct channel')
        need('elf' in config['wokwi'], 'Target needs the linked ELF to verify the compiled GPIO table')
        firmware = role('firmware').read_bytes()
        details = verify_merged(by_name[config['wokwi']['elf']].read_bytes(), firmware, outputs)
        attrs = parts['esp']['attrs']
        need(target['type'] == 'board-esp32-s3-devkitc-1' and
             [attrs.get(k) for k in ('flashSize','psramSize','psramType')] == ['8','8','octal'],
             'Incorrect S3 execution carrier or memory configuration')
        buttons = ('SET1','SET2','SET3','SET4','CLEAR','QUERY','RUN')
        button_roots = set()
        for i, label in enumerate(buttons):
            button = f'btn{i}'
            wire = root('fixture:' + label)
            need(button in parts and parts[button]['type']=='wokwi-pushbutton'
                 and parts[button]['attrs']['label']==label and root(button+':1.l')==wire
                 and root(button+':2.l')==root('esp:GND.1') and wire not in roots.values()
                 and wire not in button_roots, 'Miswired or mislabeled fixture control: '+label)
            button_roots.add(wire)
        need(terminal_map['J3.3']=='fixture:RX' and terminal_map['J3.4']=='fixture:TX'
             and root('esp:TX')==root('fixture:RX') and root('esp:RX')==root('fixture:TX'),
             'UART instrumentation does not match the fixed J3 connector')
        if outputs != [4,5,6,7] or 'hardware/revision-report.json' in by_name:
            from .native_revision import MODEL, revision_plans, verify_export
            from .logic_firmware import logic_header
            required_files = {'hardware/revision-report.json', 'hardware/baseline.json',
                              'build-source-hashes.json', 'merge-map.json', 'firmware-source/src/board_config.h'}
            need(required_files <= by_name.keys(), 'Missing native revision build evidence')
            baseline = read_json(by_name['hardware/baseline.json'])
            revision = read_json(by_name['hardware/revision-report.json'])
            _, revised, _ = revision_plans(baseline, design, pcb=True)
            actual = {name.removeprefix('hardware/jlc-project/'):sha(path) for name,path in by_name.items()
                      if name.startswith('hardware/jlc-project/')}
            need(revision['status']=='board_revised' and revision['checks']['original_unchanged'] is True
                 and revision['project_sha256']==actual and revision['checks']['reopened_pcb']==current
                 and revision['parts']==verify_export(pin_reference,revised)==verify_export(netlist,revised,pcb=True),
                 'Native project or exports differ from completed revision')
            header, _, _ = logic_header(design, model=MODEL, reference='logic4_reference',
                                         baseline=baseline, exported=pin_reference)
            hashes = read_json(by_name['build-source-hashes.json'])
            need(len(hashes)==12 and all('firmware-source/'+k in by_name and
                 sha(by_name['firmware-source/'+k])==v for k,v in hashes.items())
                 and by_name['firmware-source/src/board_config.h'].read_text(encoding='utf-8')==header,
                 'Firmware sources differ from the actual revision build')
            image = read_json(by_name['merge-map.json'])
            need(all(image[k]==v for k,v in details.items()) and image['merged_sha256']==sha(role('firmware')),
                 'Stale merge metadata')
    coverage = _rows(candidate['coverage'], 'coverage')
    need({r['id'] for r in design['components']} <= set(coverage), 'Every design component needs explicit model coverage')
    native_refs = {c['props']['Designator'] for c in netlist['components'].values()}
    covered_refs = set()
    for row in coverage.values():
        fields(row, ['id', 'kind', 'designators', 'parts', 'limitations'], 'coverage')
        need(row['kind'] in ('native', 'custom', 'behavioral_substitute', 'uncovered'), 'Unknown model coverage kind')
        string(row['limitations'], 'model coverage limitations')
        need(isinstance(row['designators'], list) and row['designators'], 'Native designator coverage required')
        for ref in row['designators']:
            need(ref in native_refs and ref not in covered_refs, 'Unknown/duplicate native designator coverage')
            covered_refs.add(ref)
        need(isinstance(row['parts'], list) and all(p in parts for p in row['parts']), 'Unknown coverage part')
        need(row['parts'] or row['kind'] == 'uncovered', 'Covered component needs a diagram part')
    need(covered_refs == native_refs, 'Every JLCEDA native component needs explicit model coverage')
    models = _rows(candidate['models'], 'model')
    chip_names = set()
    for chip in config['chips']:
        need(set(chip) == {'name','binary'} and chip['name'] not in chip_names, 'Invalid/duplicate chip config')
        chip_names.add(chip['name'])
        need(chip['binary'] in by_name, 'Wokwi custom binary is not bound to candidate')
    for row in models.values():
        fields(row, ['id', 'protocol', 'role', 'parts', 'source', 'binary', 'definition', 'contract', 'independent_test'], 'model')
        need(row['protocol'] in ('I2C', 'SPI', 'UART'), 'First-stage custom digital protocols: I2C/SPI/UART')
        need(row['role'] in ('device', 'test_instrument'), 'Model role must distinguish instruments from devices')
        need(row['parts'] and all(p in parts for p in row['parts']), 'Unknown custom model part')
        for key in ('source', 'binary', 'definition', 'contract', 'independent_test'):
            need(row[key] in files, 'Missing custom model artifact: ' + key)
        need(paths[row['binary']].read_bytes().startswith(b'\0asm\x01\0\0\0'), 'Not a compiled WASM v1 module')
        definition = read_json(paths[row['definition']])
        configured = [c for c in config['chips'] if by_name[c['binary']] == paths[row['binary']]]
        need(len(configured) == 1, 'Custom binary missing/duplicated in Wokwi config')
        definition_name = str(Path(configured[0]['binary']).with_suffix('.json')).replace('\\', '/')
        need(by_name.get(definition_name) == paths[row['definition']], 'Wokwi loads a different chip definition')
        for part in row['parts']:
            need(parts[part]['type'] == 'chip-' + configured[0]['name'], 'Custom chip type differs from Wokwi config')
            for connection in diagram['connections']:
                for endpoint in connection[:2]:
                    if endpoint.startswith(part + ':'):
                        need(endpoint.split(':', 1)[1] in definition['pins'], 'Unknown custom chip pin')
    for part in parts.values():
        if part['type'].startswith('chip-'):
            need(any(part['id'] in r['parts'] for r in models.values()), 'Custom chip lacks model provenance')
    need(len(config['chips']) == len(models), 'Untracked Wokwi custom chip config')
    scenarios = _rows(candidate['scenarios'], 'scenario')
    need(scenarios, 'Interactive acceptance needs scenarios')
    required = {'target_pcb'} if version == '0.2' else set()
    # Existing UART/GPIO test instrument contract; other hardware must declare its own scenarios.
    if has_uart and four_outputs:
        required.update(('manual', 'vectors'))
        if 'timeout_ms' in facts:
            required.add('timeout')
    need(required <= scenarios.keys(), 'Missing required scenarios: ' + ', '.join(sorted(required - scenarios.keys())))
    for row in scenarios.values():
        fields(row, ['id', 'title', 'steps', 'expected', 'coverage_ids'], 'scenario')
        for key in ('title', 'steps', 'expected'): string(row[key], 'scenario ' + key)
        need(row['coverage_ids'] and all(c in coverage for c in row['coverage_ids']), 'Unknown scenario coverage')
    return paths


def prepare(candidate, base, output):
    paths = inspect(candidate, base, external=True)
    output = output.resolve()
    need(not any(p.is_relative_to(output) for p in paths.values()), 'Output contains source artifacts')
    output.mkdir(parents=True, exist_ok=False)
    prepared = deepcopy(candidate)
    for row in prepared['files']:
        target = output / 'project' / row['name']; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(paths[row['id']], target)
        need(sha(target) == row['sha256'], 'Source changed while preparing snapshot')
        row['path'] = target.relative_to(output).as_posix()
    record = {'record_version': '0.1', 'candidate': prepared,
              'candidate_sha256': fingerprint(prepared), 'observations': []}
    write_json(output / 'session.json', record)
    report = check(record, output)
    write_json(output / 'simulation-report.json', report)
    (output / 'acceptance.md').write_text(markdown(report, prepared), encoding='utf-8')
    return report


def check(record, base):
    fields(record, ['record_version', 'candidate', 'candidate_sha256', 'observations'], 'session')
    need(record['record_version'] == '0.1', 'Unsupported session version')
    candidate = record['candidate']; inspect(candidate, base)
    digest = fingerprint(candidate)
    need(digest == record['candidate_sha256'], 'Candidate changed; prepare a new revision, discard old observations')
    scenarios = {r['id'] for r in candidate['scenarios']}
    need(isinstance(record['observations'], list), 'Observations must be a list')
    states = {'agent': 'not_run', 'user': 'pending'}
    proof_hashes = {'agent': set(), 'user': set()}
    for observation in record['observations']:
        fields(observation, ['actor', 'source_kind', 'candidate_sha256', 'participant', 'observed_at',
                             'note', 'results', 'evidence'], 'observation')
        actor = observation['actor']; need(actor in states, 'Unknown observation actor')
        need(observation['source_kind'] == {'agent': 'agent_execution', 'user': 'actual_user_feedback'}[actor],
             'Agent execution cannot stand in for actual user feedback')
        need(observation['candidate_sha256'] == digest, 'Stale observation fingerprint')
        for key in ('participant', 'note'): string(observation[key], key)
        string(observation['observed_at'], 'observed_at')
        instant = datetime.fromisoformat(observation['observed_at'].replace('Z', '+00:00'))
        need(instant.tzinfo is not None, 'Observation time needs timezone')
        results = observation['results']
        need(isinstance(results, dict) and set(results) == scenarios and scenarios, 'All scenario results required')
        need(all(v in ('passed', 'failed', 'blocked', 'not_run') for v in results.values()), 'Invalid result')
        need(isinstance(observation['evidence'], list) and observation['evidence'], 'Actual observation evidence required')
        for evidence in observation['evidence']:
            fields(evidence, ['path', 'sha256', 'description'], 'observation evidence')
            string(evidence['description'], 'evidence description')
            need(isinstance(evidence['path'], str) and Path(evidence['path']).parts
                 and Path(evidence['path']).parts[0] == 'evidence', 'Prepared observation evidence must be under evidence/')
            need(sha(file_path(base, evidence['path'])) == evidence['sha256'], 'Observation evidence changed')
            proof_hashes[actor].add(evidence['sha256'])
        states[actor] = ('passed' if actor == 'agent' else 'accepted') if all(v == 'passed' for v in results.values()) else (
            'failed' if 'failed' in results.values() else 'blocked' if 'blocked' in results.values() else 'pending')
    need(not proof_hashes['agent'].intersection(proof_hashes['user']), 'Agent log reused as user feedback')
    gaps = [r['id'] for r in candidate['coverage'] if r['kind'] == 'uncovered']
    # Each reviewed adapter identifies capacitors needing a separate physical test.
    # Other gaps stay unclassified and cannot silently become physical-only omissions.
    physical = [row['id'] for row in candidate['coverage'] if row['kind'] == 'uncovered'
                and candidate['simulation_version'] == '0.2' and candidate['project_id'] == 'mixed_ctrl'
                and row['id'] in ('support_C1', 'support_C2', 'support_C3')
                and row['designators'] == [row['id'].removeprefix('support_')]]
    if (candidate['applicability']=='interactive' and candidate['simulation_version']=='0.2'
            and candidate['target'].get('hardware_model')=='ESP32-S3-DevKitC-1-N16R8'):
        physical += [row['id'] for row in candidate['coverage'] if row['kind']=='uncovered'
                     and row['id']=='bypass' and row['designators']==['C1']]
    unassigned = sorted(set(gaps) - set(physical))
    by_role = {f['role']: f['sha256'] for f in candidate['files']}
    applicable = candidate['applicability'] == 'interactive'
    records_complete = applicable and states == {'agent': 'passed', 'user': 'accepted'} and not gaps
    pcb_bound = candidate['simulation_version'] == '0.2' and applicable
    ready = records_complete and pcb_bound
    pcb_sources = {}
    if pcb_bound:
        hashes = {f['id']: f['sha256'] for f in candidate['files']}
        pcb_sources = {k: hashes[v] for k, v in candidate['pcb_test']['source_files'].items()}
    return {'status': 'simulation_records_complete' if records_complete else 'not_applicable' if not applicable else 'pending_or_blocked',
            'report_version': '0.2', 'project_id': candidate['project_id'],
            'design_sha256': by_role['design'], 'firmware_sha256': by_role.get('firmware'),
            'observation_sha256': {a: sorted(hashes) for a, hashes in proof_hashes.items()},
            'candidate_sha256': digest, 'applicability': candidate['applicability'],
            'agent': states['agent'], 'user': states['user'], 'uncovered_components': gaps,
            'acceptance_target': 'jlc_generated_pcb_with_separate_checks' if pcb_bound else 'firmware_interface_only',
            'pcb_source_sha256': pcb_sources,
            'digital_scenarios_complete': applicable and not unassigned and states == {'agent': 'passed', 'user': 'accepted'},
            'unverified_physical_scope': physical, 'unassigned_coverage_gaps': unassigned,
            'target_pcb_checks_bound': pcb_bound, 'whole_board_physical_simulation': 'not_performed',
            'ready_for_pcb_finalization_from_simulation_records': ready,
            'factory_approval': 'not_evaluated', 'physical_board': 'not_evaluated', 'limits': LIMITS}


def observe(record, base, observation, observation_base, output):
    """Import an actual run/feedback into a new snapshot, leaving old bytes intact."""
    check(record, base)
    need(observation.get('candidate_sha256') == record['candidate_sha256'], 'Stale feedback/run fingerprint')
    output = output.resolve(); base = base.resolve()
    need(not output.exists() and not output.is_relative_to(base) and not base.is_relative_to(output),
         'Observation output must be a new directory outside the existing snapshot')
    output.mkdir(parents=True, exist_ok=False)
    # Only recorded payload and evidence belong in the next snapshot. Do not
    # carry along unrelated notes, local tokens or caches left beside a session.
    recorded = [row['path'] for row in record['candidate']['files']]
    recorded += [row['path'] for previous in record['observations'] for row in previous['evidence']]
    for relative in set(recorded):
        path = file_path(base, relative)
        target = output / relative; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    updated = deepcopy(record); observation = deepcopy(observation)
    index = len(updated['observations'])
    for i, row in enumerate(observation['evidence']):
        path = file_path(observation_base, row['path'], external=True)
        need(sha(path) == row['sha256'], 'Incoming observation evidence changed')
        target = output / 'evidence' / f'{index}-{i}{path.suffix}'
        target.parent.mkdir(exist_ok=True); shutil.copyfile(path, target)
        row['path'] = target.relative_to(output).as_posix()
    updated['observations'].append(observation)
    report = check(updated, output)
    write_json(output / 'session.json', updated); write_json(output / 'simulation-report.json', report)
    (output / 'acceptance.md').write_text(markdown(report, updated['candidate']), encoding='utf-8')
    return report


def markdown(report, candidate):
    lines = ['# Wokwi 配套用户仿真验收', '',
             '主交付：嘉立创 EDA 原生可编辑工程，用于嘉立创比赛；仿真不替代硬件工程、制造审核或实板。', '',
             f"版本：{candidate['revision']}；指纹：`{report['candidate_sha256']}`", '',
             f"Agent：{report['agent']}；用户：{report['user']}。无真实用户反馈保持 pending。", '']
    lines += ['测试对象：' + report['acceptance_target'] + '。', '',
              '开发板模型只承担MCU执行；只有PCB原生/焊盘/CAM绑定检查才属于目标板验证。Wokwi不提供整板物理仿真。', '']
    if 'bypass' in report['unverified_physical_scope']:
        target = candidate['target']
        lines += [f"采购板：{target['hardware_model']} {target['revision']}。自设计部分：嘉立创 EDA 温度扩展板。", '',
                  f"合并 BIN SHA256：`{report['firmware_sha256']}`。以下均为操作步骤与预期，实际运行另见记录。", '']
    for scenario in candidate['scenarios']:
        lines += [f"## {scenario['id']} · {scenario['title']}", '', scenario['steps'], '',
                  '预期：' + scenario['expected'], '']
    lines += ['## 模型覆盖', '', '| 器件/位号 | 类别 | 限制 |', '| --- | --- | --- |']
    for row in candidate['coverage']:
        lines.append(f"| {row['id']} / {', '.join(row['designators']) or '独立采购板'} | {row['kind']} | {row['limitations']} |")
    if 'bypass' in report['unverified_physical_scope']:
        lines += ['', '待单独验证：C1 去耦、开发板带载供电、线束与 I²C 波形、热响应和标定。数字场景不包含这些结果。']
    elif report['unverified_physical_scope']:
        lines += ['', '待单独验证：C1/C2 供电去耦、C3 与 EN 复位瞬态。需电路分析和实板测量，不能以数字操作代替。']
    if report['unassigned_coverage_gaps']:
        lines += ['', '未覆盖、需明确验证方式：' + '、'.join(report['unassigned_coverage_gaps']) + '。']
    lines += ['', '用户可用文字反馈场景、实际现象、问题及接受/拒绝；由宿主保存原反馈并导入版本记录，无需手写 JSON。', '']
    return '\n'.join(lines)
