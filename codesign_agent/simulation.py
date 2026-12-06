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
    fields(candidate, ['simulation_version', 'project_id', 'revision', 'applicability', 'reason',
                       'files', 'target', 'mappings', 'auxiliary_mappings', 'coverage', 'models', 'scenarios'], 'simulation candidate')
    need(candidate['simulation_version'] == '0.1', 'Unsupported simulation version')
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
    if candidate['applicability'] == 'not_applicable':
        need(not candidate['scenarios'] and not candidate['mappings'] and not candidate['auxiliary_mappings'] and not candidate['models'],
             'Non-applicable package cannot claim interactive results')
        need(candidate['target'] is None and not candidate['coverage'], 'Non-applicable target must be null')
        return paths
    role('firmware'); role('firmware_build'); role('diagram'); role('wokwi_config'); role('jlc_project')
    netlist = read_json(role('schematic_netlist'))
    target = candidate['target']
    fields(target, ['part', 'type', 'hardware_model', 'designator', 'pin_map', 'eda_pin_names', 'limitations'], 'target')
    for key in ('part', 'type', 'hardware_model', 'limitations'): string(target[key], key)
    facts = {r['id']: r['value'] for r in design['facts']}
    controller = next(r for r in design['components'] if r['role'] == 'controller')
    need(facts[controller['model_fact']] == target['hardware_model'], 'Target silently replaces controller')
    eda_controller = [c for c in netlist['components'].values() if c['props']['Designator'] == target['designator']]
    need(len(eda_controller) == 1 and eda_controller[0]['props']['Manufacturer Part'] == target['hardware_model'],
         'JLCEDA netlist controller identity differs')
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
             and pad[0]['name'] == target['eda_pin_names'].get(hardware_pin), 'JLCEDA netlist pin/net differs from contract')
        need(hardware_pin in target['pin_map'], 'Hardware pin missing from target map')
        endpoint = target['part'] + ':' + target['pin_map'][hardware_pin]
        need(row['endpoint'] == endpoint, 'Mapped simulator pin differs from hardware map')
        need(isinstance(row['peers'], list) and row['peers'], 'Mapping peers required')
        for peer in row['peers']:
            need(peer.split(':')[0] in parts and root(endpoint) == root(peer), 'Diagram is disconnected: ' + symbol)
    need(isinstance(candidate['auxiliary_mappings'], list), 'Auxiliary mappings must be a list')
    for row in candidate['auxiliary_mappings']:
        fields(row, ['gpio_fact', 'eda_pin', 'eda_net', 'endpoint', 'peers'], 'auxiliary mapping')
        need(row['gpio_fact'] in facts and type(facts[row['gpio_fact']]) is int, 'Missing GPIO fact')
        hardware_pin = 'GPIO' + str(facts[row['gpio_fact']])
        need(hardware_pin in target['pin_map'], 'Missing auxiliary simulator pin')
        endpoint = target['part'] + ':' + target['pin_map'][hardware_pin]
        pad = [p for p in eda_controller[0]['pinInfoMap'].values() if p['number'] == row['eda_pin']]
        need(row['endpoint'] == endpoint and len(pad) == 1 and pad[0]['net'] == row['eda_net']
             and pad[0]['name'] == target['eda_pin_names'].get(hardware_pin), 'Auxiliary JLCEDA/firmware GPIO mapping differs')
        need(row['peers'] and all(peer.split(':')[0] in parts and root(endpoint) == root(peer) for peer in row['peers']),
             'Auxiliary diagram is disconnected')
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
    applicable = candidate['applicability'] == 'interactive'
    ready = applicable and states == {'agent': 'passed', 'user': 'accepted'} and not gaps
    return {'status': 'simulation_records_complete' if ready else 'not_applicable' if not applicable else 'pending_or_blocked',
            'candidate_sha256': digest, 'applicability': candidate['applicability'],
            'agent': states['agent'], 'user': states['user'], 'uncovered_components': gaps,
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
    for scenario in candidate['scenarios']:
        lines += [f"## {scenario['id']} · {scenario['title']}", '', scenario['steps'], '',
                  '预期：' + scenario['expected'], '']
    lines += ['## 模型覆盖', '', '| 器件/位号 | 类别 | 限制 |', '| --- | --- | --- |']
    for row in candidate['coverage']:
        lines.append(f"| {row['id']} / {', '.join(row['designators'])} | {row['kind']} | {row['limitations']} |")
    lines += ['', '用户可用文字反馈场景、实际现象、问题及接受/拒绝；由宿主保存原反馈并导入版本记录，无需手写 JSON。', '']
    return '\n'.join(lines)
