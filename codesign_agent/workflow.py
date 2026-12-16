"""Local engineering workflow, immutable revisions and scoped recheck requests.

This tracks the host's real work. It never runs EDA/builds or invents approvals.
The web interface can request changes; execution evidence is imported by the host.
"""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import os
import threading

from .production import SHA, fields, identifier, need, read_json, sha, string, write_json

STAGES = [
    ('inventory', '硬件盘点', []), ('requirements', '需求确认', ['inventory']),
    ('solution', '方案选择', ['requirements']),
    ('circuit', '电路与连接设计', ['solution']), ('firmware', '程序设计', ['solution']),
    ('agent_test', 'Agent自测', ['circuit', 'firmware']),
    ('user_test', '用户仿真验收', ['agent_test']),
    ('pcb', 'PCB设计与检查', ['circuit']),
    ('manufacturing', '制造审核', ['pcb', 'user_test']),
    ('physical', '实板验证', ['manufacturing']),
    ('delivery', '项目交付', ['physical', 'user_test']),
]
STAGE_IDS = {r[0] for r in STAGES}
FORMS = {
    'development_board': {'title': '成品开发板 + 扩展板', 'custom': '扩展板',
        'deliverables': ['准确板卡型号/硬件版本及来源', '连接、供电与装配资料', '自设计扩展板的嘉立创EDA原生工程、BOM/C编号与制造文件']},
    'module': {'title': '主控模组 + 定制底板', 'custom': '模组底板',
        'deliverables': ['准确模组型号及资料', '底板嘉立创EDA原生工程', '原生BOM/准确C编号、制造文件与审核资料']},
    'chip': {'title': '裸芯片 + 定制主板', 'custom': '完整主板',
        'deliverables': ['准确主控/最小系统与电气依据', '主板嘉立创EDA原生工程', '原生BOM/准确C编号、制造文件与审核资料']},
}
AREAS = {
    'requirements': ('产品行为/主控方案', {'requirements'}),
    'pins': ('引脚/通信接口', {'circuit', 'firmware'}),
    'power': ('供电/器件', {'solution'}),
    'mechanical': ('尺寸/外壳/安装', {'pcb', 'physical'}),
    'firmware': ('程序行为', {'firmware', 'agent_test'}),
    'models': ('仿真模型/验收场景', {'agent_test'}),
    'electrical': ('电路工况/边界条件', {'electrical'}),
    'bench': ('测点/验收方法', {'bench'}),
    'assembly': ('装配/送审文件', {'assembly'}),
    'documentation': ('仅说明文字', set()),
}
STATUSES = {'pending', 'in_progress', 'awaiting_user', 'blocked', 'completed', 'not_applicable', 'stale'}
KINDS = {'design_record', 'tool_execution', 'agent_execution', 'user_feedback', 'factory_reply', 'physical_measurement', 'firmware_image'}


def now(): return datetime.now(timezone.utc).isoformat()


def configuration(delivery, firmware):
    fields(delivery, ['form', 'custom_pcb', 'rationale', 'purchased'] +
           (['test_scope'] if 'test_scope' in delivery else []), 'hardware delivery')
    if 'test_scope' in delivery:
        need(delivery['test_scope'] in ('interface_only', 'target_pcb') and
             (delivery['custom_pcb'] or delivery['test_scope'] == 'interface_only'), 'Invalid verification scope')
    need(delivery['form'] in FORMS and type(delivery['custom_pcb']) is bool, 'Invalid hardware form/custom_pcb')
    need(delivery['custom_pcb'] or delivery['form'] == 'development_board', 'Module/chip forms require a custom PCB')
    string(delivery['rationale'], 'hardware rationale')
    need(isinstance(delivery['purchased'], list), 'Purchased hardware must be a list')
    seen = set()
    for item in delivery['purchased']:
        fields(item, ['id', 'model', 'locked', 'source', 'note'] +
               (['revision'] if 'revision' in item else []), 'purchased hardware')
        if 'revision' in item:
            string(item['revision'], 'hardware revision')
        identifier(item['id'], 'purchased ID'); need(item['id'] not in seen, 'Duplicate purchased hardware'); seen.add(item['id'])
        for key in ['model', 'source', 'note']: string(item[key], key)
        need(type(item['locked']) is bool, 'Hardware lock must be boolean')
    fields(firmware, ['generate', 'reference', 'modification', 'runnable'], 'firmware options')
    need(all(type(firmware[key]) is bool for key in ('generate','reference','runnable')), 'Firmware options must be independent booleans')
    if firmware['reference']:
        need(firmware['modification'] in ('forbidden', 'allowed', 'unspecified'), 'Invalid reference modification permission')
    else:
        need(firmware['modification'] == 'not_applicable', 'No reference source: modification must be not_applicable')
    if delivery['form'] == 'development_board':
        need(delivery['purchased'], 'Purchased board identity required')


def stages_for(state):
    if state.get("workflow_version") not in ("0.3", "0.4", "0.5", "0.6"):
        return STAGES
    from .workflow_circuit import STAGE
    from .workflow_bench import STAGE as PLAN
    extra = [STAGE, PLAN] if state["workflow_version"] in ("0.4", "0.5", "0.6") else [STAGE]
    if state["workflow_version"]=="0.6":
        from .workflow_assembly import STAGE as ASSEMBLY
        extra.append(ASSEMBLY)
    return [*STAGES[:8], *extra, *STAGES[8:]]


def applicable(stage, state):
    if stage in ("electrical", "bench", "assembly"):
        return state["delivery"]["custom_pcb"] and test_scope(state)=="target_pcb"
    if stage in ('pcb', 'manufacturing') and not state['delivery']['custom_pcb']: return False
    if stage == 'firmware' and not state['firmware']['generate']: return False
    if stage == 'user_test' and not state['firmware']['runnable']: return False
    return True


def test_scope(state):
    delivery = state["delivery"]
    return delivery.get("test_scope", "target_pcb" if delivery["custom_pcb"] else "interface_only")


def dependency_graph(state):
    """Single source for validation, visual edges, preview and record replacement."""
    graph = {key: [k for k in deps if applicable(k, state)]
             for key, _, deps in stages_for(state) if applicable(key, state)}
    if test_scope(state) == "target_pcb":
        graph["agent_test"].append("pcb")
    prerequisite = "user_test" if "user_test" in graph else "agent_test"
    if "manufacturing" in graph:
        graph["manufacturing"] = ["pcb", prerequisite]
        if "electrical" in graph:
            graph["manufacturing"].append("electrical")
        if "assembly" in graph:
            graph["manufacturing"].append("assembly")
    else:
        graph["physical"] = [prerequisite]
    if "bench" in graph:
        graph["physical"].append("bench")
    return graph


def areas_for(state):
    graph = dependency_graph(state)
    return {key: value for key, value in AREAS.items() if key not in ("electrical", "bench", "assembly") or key in graph}


def affected_stages(state, roots):
    graph = dependency_graph(state)
    result = set(roots) & graph.keys()
    frontier = list(result)
    while frontier:
        parent = frontier.pop()
        for key, deps in graph.items():
            if parent in deps and key not in result:
                result.add(key)
                frontier.append(key)
    return result


def _document_pairs(row, base):
    for proof in row["evidence"]:
        path = base / proof["path"]
        if path.suffix.lower() == ".json" and path.stat().st_size <= 2_000_000:
            data = read_json(path)
            if isinstance(data, dict):
                yield proof, data


def _stage_documents(row, base):
    for _, data in _document_pairs(row, base):
        yield data


def _check_expansion_board(plan, board, sources, row, base, checked):
    """Match actual JLCEDA records independently of the workflow's displayed summary."""
    from .devkit_board import layout_identity
    from .devkit_probe import check_points
    from .native_revision import document, verify_export
    from .pcb_test import decode_native, native_consistency
    files = {p["sha256"]: base / p["path"] for p in row["evidence"]}
    paths = {k: files[v] for k, v in sources.items()}
    key = ("expansion", tuple(sorted(sources.items())), plan["i2c"]["address"])
    if key not in checked:
        raw = decode_native(paths["pcb_native"])
        netlist = read_json(paths["pcb_netlist"])
        rb = read_json(paths["pcb_readback"])
        verify_export(netlist, plan, pcb=True)
        layout_identity(document(paths["pcb_native"], "PCB", raw["pcb_uuid"]), plan)
        check_points(raw, paths["gerber"])
        checked[key] = raw["pcb_uuid"], native_consistency(raw, rb, netlist, expansion=True)
    need(checked[key] == (board["pcb_uuid"], board["native_consistency"]),
         "Expansion board does not match the actual PCB, readback or netlist")


def _check_expansion_review(stage, base, project, sources, report_hash):
    """A factory document alone cannot stand in for the review of this exact PCB."""
    if stage["status"] not in ("completed", "blocked", "in_progress"):
        return
    proposals = [p for p in _stage_documents(stage, base) if "release_eligible_from_records" in p]
    completed = stage["status"] == "completed"
    need(len(proposals) <= 1 and (not completed or proposals), "Expected one current manufacturing review")
    for proposal in proposals:
        inputs = {f["id"]: f["sha256"] for f in proposal["files"]}
        need(proposal["project_id"] == project and proposal["purpose"] == "actual"
             and len(inputs) == len(proposal["files"])
             and inputs.get("fab") == sources["fabrication"] and inputs.get("board") == sources["pcb_native"]
             and inputs.get("validation") == report_hash
             and proposal["parts"] == proposal["placements"] == 5,
             "Manufacturing review is blocked or belongs to another PCB revision")
        if completed:
            need(proposal["release_eligible_from_records"] is True and proposal["recorded_checks_complete"] is True
                 and proposal["status"] == "review_records_complete" and not proposal["blockers"]
                 and {"local_verification", "factory_dfm", "materials_placement", "final_production_review",
                      "issue_K01", "issue_K02", "issue_K03", "issue_K04"} <= set(proposal["accepted_checks"]),
                 "Incomplete expansion manufacturing review")


def _check_expansion(state, by_id, base, spec, checked):
    """Tie a completed kit solution, each board and each built image to its active spec."""
    from .devkit import expansion
    plan = expansion(spec)
    kit, bus = plan["purchased"], plan["i2c"]
    delivery = state["delivery"]
    controller = [p for p in delivery["purchased"] if p["id"] == "controller"]
    need(delivery["form"] == "development_board" and delivery["custom_pcb"] and
         test_scope(state) == "target_pcb" and len(controller) == 1 and
         controller[0]["model"] == kit["controller"] and controller[0].get("revision") == kit["revision"]
         and controller[0]["locked"] is True, "Expansion workflow requires the locked purchased board and revision")
    log = None
    if by_id["circuit"]["status"] == "completed":
        native = [d for d in _stage_documents(by_id["circuit"], base)
                  if "project_sha256" in d or d.get("status") == "schematic_verified"]
        need(len(native) == 1, "Missing current expansion project report")
        log = native[0]
        expected = {k: sorted(v) for k, v in plan["nets"].items()}
        if log["status"] == "schematic_verified":
            need(log["input_sha256"] in {p["sha256"] for p, d in _document_pairs(by_id["solution"], base) if d == spec}
                 and log["checks"]["schematic_drc"] == log["checks"]["reopen"] == "passed"
                 and log["format_summary"]["error"] == 0 and log["i2c"] == bus
                 and {k: sorted(v) for k, v in log["actual_nets"].items()} == expected,
                 "Expansion schematic differs from the active design")
        else:
            verified = log.get("checks", log)
            need(log["status"] in ("board_verified", "board_revised") and verified["original_unchanged"] is True
                 and verified["reopened_pcb"]["networks"] == expected
                 and verified["schematic_format"]["error"] == 0,
                 "Expansion circuit evidence belongs to a different design")
    if by_id["firmware"]["status"] == "completed":
        maps = [d for d in _stage_documents(by_id["firmware"], base) if "i2c_profile" in d]
        images = [p for p in by_id["firmware"]["evidence"] if p["kind"] == "firmware_image"]
        wanted = [bus["sda"], bus["scl"], bus["address"], bus["frequency_hz"]]
        need(len(maps) == len(images) == 1 and maps[0]["i2c_profile"] == wanted and
             maps[0]["merged_sha256"] == images[0]["sha256"], "Firmware address or image does not match the expansion")
        from .logic_image import verify_merged
        elfs = [p for p in by_id["firmware"]["evidence"] if p["path"].endswith(".elf")]
        need(len(elfs)==1 and elfs[0]["sha256"] == maps[0]["elf_sha256"], "Missing current expansion ELF")
        key = (elfs[0]["sha256"], images[0]["sha256"], tuple(wanted))
        if key not in checked:
            checked[key] = verify_merged((base / elfs[0]["path"]).read_bytes(),
                                         (base / images[0]["path"]).read_bytes(), wanted, expansion=True)
        compiled = checked[key]
        need(all(maps[0].get(k)==v for k,v in compiled.items()), "Wrong expansion image metadata")
    if by_id["pcb"]["status"] == "completed":
        from .devkit_firmware import PROFILE, PCB_INPUTS
        proofs = [(p, d) for p, d in _document_pairs(by_id["pcb"], base) if "pcb_test_version" in d]
        need(len(proofs)==1, "Expected one expansion PCB proof")
        proof, board = proofs[0]
        sources=board.get("source_files_sha256",{})
        hashes={r["sha256"] for r in by_id["pcb"]["evidence"]}
        need(board.get("profile")==PROFILE and board["status"]=="pcb_connectivity_checks_passed" and
             board["cam_connectivity"]["status"]=="passed" and
             board["cam_connectivity"]["address_7bit"]==bus["address"] and
             board["native_consistency"]["networks"]=={k:sorted(v) for k,v in plan["nets"].items()}
             and set(sources)==set(PCB_INPUTS) and set(sources.values())<=hashes,
             "Expansion workflow PCB address, networks or five source files differ")
        _check_expansion_board(plan, board, sources, by_id["pcb"], base, checked)
        from .native_revision import PCB
        if log and log["status"] == "schematic_verified":
            builds = [d for d in _stage_documents(by_id["pcb"], base) if d.get("status") == "board_verified"]
            need(len(builds) == 1 and builds[0]["documents"]["pageId"] == log["page_id"],
                 "Expansion PCB was not produced from the current sheet")
            log = builds[0]
        need(log and log["project_sha256"][PCB] == sources["pcb_native"] and log["documents"]["pcbId"] == board["pcb_uuid"],
             "Expansion PCB differs from the verified native project")
        _check_expansion_review(by_id["manufacturing"], base, state["project"]["id"], sources, proof["sha256"])
        if by_id["agent_test"]["status"] in ("blocked","in_progress"):
            reports = [d for d in _stage_documents(by_id["agent_test"],base) if "acceptance_target" in d]
            if reports:
                need(len(reports)==1 and reports[0].get("pcb_source_sha256")==sources and
                     reports[0].get("design_sha256") in {r["sha256"] for r in by_id["solution"]["evidence"]}
                     and reports[0].get("firmware_sha256") in {r["sha256"] for r in by_id["firmware"]["evidence"]
                                                          if r["kind"]=="firmware_image"},
                     "Pending test evidence is for a different expansion, design or firmware")


def _check_design(state, by_id, base, checked):
    from .spec import validate as validate_spec
    active = []
    for stage in ("requirements", "solution"):
        row = by_id[stage]
        if row["status"] != "completed":
            continue
        for data in _stage_documents(row, base):
            if "spec_version" not in data:
                continue
            need(validate_spec(data)["status"] == "spec_checks_passed", "Invalid workflow design evidence")
            need(data["project"]["id"] == state["project"]["id"], "Workflow design project differs")
            active.append((stage,data))
            if data["spec_version"] == "0.2":
                options = data["workflow"]
                actual = state["firmware"]
                need((options["generate_firmware"], options["reference_source"] is not None,
                      options["reference_modification"] or "not_applicable") ==
                     (actual["generate"], actual["reference"], actual["modification"]),
                     "Firmware options differ from active design evidence")
    if by_id["solution"]["status"]=="completed" and any("expansion" in d for _,d in active):
        need(any(stage=="solution" for stage,_ in active) and all(d==active[0][1] for _,d in active),
             "Expansion requirements and solution must use one design")
        _check_expansion(state, by_id, base, active[0][1], checked)


def _check_target(state, by_id, base):
    """Match the active design, PCB/CAM, firmware and original observation bytes."""
    if test_scope(state) != "target_pcb":
        return
    board, agent, user = (by_id[key] for key in ("pcb", "agent_test", "user_test"))
    if agent["status"] != "completed":
        return
    sources = [d.get("source_files_sha256") for d in _stage_documents(board, base)
               if d.get("pcb_test_version") == "0.1" and d.get("status") == "pcb_connectivity_checks_passed"]
    reports = [d for d in _stage_documents(agent, base) if "acceptance_target" in d]
    needs_report = state["firmware"]["runnable"] and (
        state["workflow_version"] in ("0.2", "0.3", "0.4", "0.5", "0.6") or user["status"] == "completed")
    if needs_report or reports:
        need(len(reports) == 1, "Target feedback needs a bound agent simulation report")
        need(len(sources) == 1 and isinstance(sources[0], dict) and
             set(sources[0]) == {"pcb_native", "pcb_readback", "pcb_netlist", "fabrication", "gerber"}
             and all(isinstance(v, str) and SHA.fullmatch(v) for v in sources[0].values()),
             "Target requires one complete PCB source identity")
    for d in _stage_documents(agent, base):
        if "pcb_test_version" in d:
            need(d.get("source_files_sha256") in sources, "Agent test refers to a different PCB")
    if not reports:
        return  # Already archived 0.1 observations can be viewed but never approve a new release.
    design = {e["sha256"] for key in ("requirements", "solution") for e in by_id[key]["evidence"]
              if e["path"].endswith(".json") and (base / e["path"]).stat().st_size <= 2_000_000
              and "spec_version" in read_json(base / e["path"])}
    image_stage = "firmware" if state["firmware"]["generate"] else "solution"
    images = {e["sha256"] for e in by_id[image_stage]["evidence"] if e["kind"] == "firmware_image"}
    def verify(report, row, actor, kind):
        need(report.get("report_version") == "0.2" and report.get("project_id") == state["project"]["id"]
             and report.get("acceptance_target") == "jlc_generated_pcb_with_separate_checks"
             and report.get("applicability") == "interactive" and report.get("agent") == "passed"
             and report.get("target_pcb_checks_bound") is True and report.get("pcb_source_sha256") == sources[0]
             and isinstance(report.get("candidate_sha256"), str) and SHA.fullmatch(report["candidate_sha256"]),
             "Simulation report not bound to current project and PCB")
        need(len(design) == 1 and report.get("design_sha256") in design, "Simulation design evidence differs")
        need(len(images) == 1 and report.get("firmware_sha256") in images, "Simulation firmware image differs")
        hashes = report.get("observation_sha256", {}).get(actor, [])
        need(isinstance(hashes, list) and hashes and
             any(e["sha256"] in hashes and e["kind"] == kind for e in row["evidence"]),
             "Missing original " + actor + " evidence for current simulation")
    active = reports[0]
    verify(active, agent, "agent", "agent_execution")
    if user["status"] == "completed":
        feedback = [d for d in _stage_documents(user, base) if "acceptance_target" in d]
        need(len(feedback) == 1, "Target feedback needs one bound user simulation report")
        report = feedback[0]
        verify(report, user, "user", "user_feedback")
        need(report["candidate_sha256"] == active["candidate_sha256"] and report.get("user") == "accepted"
             and report.get("digital_scenarios_complete") is True
             and report["observation_sha256"].get("agent") == active["observation_sha256"]["agent"]
             and not set(report["observation_sha256"]["user"]) & set(active["observation_sha256"]["agent"]),
             "Stale or incomplete user feedback for current PCB")
        if by_id["manufacturing"]["status"] == "completed":
            need(report.get("ready_for_pcb_finalization_from_simulation_records") is True and
                 report.get("uncovered_components") == [], "Unresolved PCB simulation coverage")


def validate(state, base, *, _checked=None):
    checked = {} if _checked is None else _checked
    need(state['workflow_version'] in ('0.1', '0.2', '0.3', '0.4', '0.5', '0.6'), 'Unsupported workflow version')
    fields(state['project'], ['id', 'title'], 'project')
    identifier(state['project']['id'], 'project ID'); string(state['project']['title'], 'project title')
    configuration(state['delivery'], state['firmware'])
    expected = {key for key, _, _ in stages_for(state)}
    need({r['id'] for r in state['stages']} == expected and len(state['stages']) == len(expected), 'Incomplete/duplicate workflow stages')
    graph = dependency_graph(state)
    by_id = {s['id']: s for s in state['stages']}
    for row in state['stages']:
        fields(row, ['id', 'status', 'note', 'blockers', 'evidence', 'stale_reason'], 'stage')
        need(row['status'] in STATUSES, 'Invalid stage state')
        string(row['note'], 'stage note'); need(isinstance(row['blockers'], list) and all(isinstance(v,str) and v for v in row['blockers']), 'Invalid blockers')
        need(isinstance(row['evidence'], list), 'Evidence must be a list')
        for proof in row['evidence']:
            fields(proof, ['path', 'sha256', 'kind', 'description'], 'workflow evidence')
            string(proof['description'], 'evidence description'); need(proof['kind'] in KINDS, 'Invalid evidence kind')
            relative=Path(proof['path']); need(not relative.is_absolute() and relative.parts and relative.parts[0]=='evidence', 'Evidence must be inside snapshot evidence/')
            if relative not in checked:
                path = (base / relative).resolve()
                need(path.is_relative_to((base/'evidence').resolve()) and path.is_file(),
                     'Evidence path escapes snapshot or is missing')
                checked[relative] = sha(path)
            need(checked[relative] == proof['sha256'], 'Workflow evidence changed: '+proof['path'])
        if not applicable(row['id'], state):
            need(row['status']=='not_applicable', 'Non-applicable stage must be explicit')
        else: need(row['status']!='not_applicable', 'Applicable stage cannot be skipped')
        if row['status']=='completed':
            need(row['evidence'] and not row['blockers'], 'Completed stage needs evidence and no unresolved blockers')
            required={'user_test':'user_feedback','manufacturing':'factory_reply','physical':'physical_measurement'}.get(row['id'])
            need(not required or any(e['kind']==required for e in row['evidence']), 'Agent/other evidence cannot replace '+str(required))
            need(all(by_id[d]['status'] == 'completed' for d in graph[row['id']]),
                 'Completed stage has unresolved upstream dependencies')
    _check_design(state, by_id, base, checked)
    _check_target(state, by_id, base)
    if 'electrical' in by_id:
        from .workflow_circuit import validate_stage
        validate_stage(state, base, by_id['electrical'], checked)
    if 'bench' in by_id:
        from .workflow_bench import validate_stage as validate_plan
        validate_plan(state, base, by_id['bench'], checked)
    from .workflow_assembly import validate as validate_assembly
    validate_assembly(state, base, checked)
    from .workflow_scope import validate as validate_scope
    validate_scope(state, base, checked)
    if state['delivery']['form'] == 'development_board' and by_id['solution']['status'] == 'completed':
        need(any(p.get('revision') and p['id'] == 'controller' for p in state['delivery']['purchased']),
             'Completed development board solution requires controller model and hardware revision')
    if by_id['manufacturing']['status'] == 'completed' and state['firmware']['runnable']:
        need(test_scope(state) == 'target_pcb', 'Interface-only tests cannot release a custom PCB')
    delivery=next(r for r in state['stages'] if r['id']=='delivery')
    if delivery['status']=='completed':
        need(all(r['status'] in ('completed','not_applicable') for r in state['stages']), 'Delivery still has open stage gates')
    return state


def normalize(state):
    for row in state['stages']:
        if not applicable(row['id'],state):
            row.update(status='not_applicable', stale_reason='')
        elif row['status']=='not_applicable': row.update(status='pending', evidence=[], blockers=[], stale_reason='')


def preview(state, change):
    fields(change, ['base_revision', 'stage', 'areas', 'note', 'configuration'], 'change request')
    need(change['base_revision']==state['revision'], 'Revision conflict: reload before saving')
    need(change['stage'] in {key for key, _, _ in stages_for(state)}, 'Unknown stage')
    string(change['note'], 'change note')
    need(len(change['note'])<=12000, 'Change note too long')
    need(isinstance(change['areas'],list) and change['areas'] and all(a in areas_for(state) for a in change['areas']), 'Choose a valid change area')
    result=deepcopy(state)
    affected=set().union(*(AREAS[a][1] for a in change['areas']))
    if change['configuration'] is not None:
        need(change['stage']=='solution', 'Configuration changes belong to solution')
        fields(change['configuration'],['delivery','firmware'],'configuration')
        d=change['configuration']['delivery']; f=change['configuration']['firmware']; configuration(d,f)
        before={p['id']:p for p in state['delivery']['purchased'] if p['locked']}
        after={p['id']:p for p in d['purchased']}
        need(all(key in after and after[key]['model']==p['model'] and after[key].get('revision')==p.get('revision') and after[key]['locked'] for key,p in before.items()), 'Locked purchased hardware cannot be silently replaced')
        if d!=state['delivery']: affected.add('solution')
        if f!=state['firmware']:
            affected |= AREAS['firmware'][1]
            if any(f[k] != state['firmware'][k] for k in ('generate', 'reference', 'modification')):
                affected.add('requirements')
        result.update(delivery=deepcopy(d), firmware=deepcopy(f))
    normalize(result)
    affected=affected_stages(result, affected)
    return result, [key for key,_,_ in stages_for(result) if key in affected]


class Store:
    def __init__(self, root):
        self.root=Path(root).resolve(); self.lock=threading.RLock()

    def load(self, revision=None):
        head=read_json(self.root/'HEAD.json')
        return self._load(revision, head, {})

    def _load(self, revision, head, checked):
        revision=head['revision'] if revision is None else revision
        need(type(revision) is int and 1<=revision<=head['revision'], 'Unknown revision')
        path=self.root/'revisions'/f'{revision:06d}.json'
        state=read_json(path)
        need(state['revision']==revision, 'Revision identity differs')
        if revision==head['revision']: need(sha(path)==head['sha256'], 'HEAD revision bytes changed')
        return validate(state, self.root, _checked=checked)

    def _save(self,state):
        from .workflow_scope import expire
        expire(state)
        validate(state,self.root)
        path=self.root/'revisions'/f"{state['revision']:06d}.json"
        with path.open('x',encoding='utf-8') as handle:
            import json
            handle.write(json.dumps(state,ensure_ascii=False,indent=2)+'\n')
        temp=self.root/'HEAD.tmp'
        write_json(temp,{'revision':state['revision'],'sha256':sha(path)})
        os.replace(temp,self.root/'HEAD.json')
        return state

    def view(self,revision=None):
        # Recheck all historical records, but hash identical files only once per
        # response. Never reuse results after a reload or between requests.
        head = read_json(self.root / "HEAD.json")
        checked = {}
        state = self._load(revision, head, checked)
        history = []
        for i in range(1, head["revision"] + 1):
            item = state if i == state["revision"] else self._load(i, head, checked)
            history.append({k: item[k] for k in ("revision", "created_at", "event")})
        stages=[]
        graph = dependency_graph(state)
        for key,title,deps in stages_for(state):
            row=deepcopy(next(s for s in state['stages'] if s['id']==key))
            row.update(title=title, dependencies=graph.get(key, []))
            if key == 'electrical' and row['status'] in ('completed', 'blocked'):
                from .workflow_circuit import identify
                result = read_json(identify(row,self.root)[".json"])
                row['study'] = dict(review=result["review"], cases=len(result["cases"]),
                                    pcb=result["basis"]["pcb_uuid"])
            if key == 'bench' and row['status']=='completed':
                from .workflow_bench import sources
                from .bench_archive import receipt
                row['plan'] = receipt(read_json(sources(row,self.root)["plan.json"]))
                from .workflow_scope import rows_for, counts
                row['scope'] = counts(rows_for(state,self.root))
            if key == 'assembly' and row['status']=='blocked':
                from .workflow_assembly import files
                from .assembly import receipt
                row['assembly'] = receipt(read_json(files(row,self.root)["assembly.json"]))
            stages.append(row)
        return dict(state=state, stages=stages, forms=FORMS,
            areas={k:v[0] for k,v in areas_for(state).items()},
            history=history, current_revision=head["revision"])

    def change(self, change):
        with self.lock:
            old=self.load(); state,affected=preview(old,change)
            next(s for s in state['stages'] if s['id']==change['stage'])['note']=change['note']
            for row in state['stages']:
                if row['id'] in affected:
                    row.update(status='stale',stale_reason=f"版本{old['revision']+1}修改请求：需宿主实施并重新验证；保留旧证据。")
            state.update(revision=old['revision']+1,created_at=now(),event={
                'kind':'change_request','stage':change['stage'],'areas':change['areas'],'note':change['note'],
                'affected':affected,'execution':'pending_host_execution'})
            return self._save(state)

    def record(self, observation, base):
        with self.lock:
            fields(observation,['base_revision','stage','status','note','blockers','evidence'],'host stage record')
            old=self.load(); need(observation['base_revision']==old['revision'],'Revision conflict: reload before recording')
            need(observation['stage']!="assembly", "Use workflow import-assembly with native PCB and BOM/CPL")
            need(observation['stage']!="bench", "Use workflow import-bench with the actual board")
            need(observation['stage']!="electrical", "Use workflow import-circuit with the actual traces")
            need(observation['stage'] in STAGE_IDS and observation['status'] in STATUSES-{'stale','not_applicable'}, 'Invalid host result')
            state=deepcopy(old); row=next(s for s in state['stages'] if s['id']==observation['stage'])
            need(applicable(row['id'], state), 'Cannot record a non-applicable stage')
            old_agent = deepcopy(row) if row['id'] == 'agent_test' and row['status'] == 'stale' else None
            if row['id'] in ('agent_test', 'user_test') and state["workflow_version"]=="0.1":
                state['workflow_version'] = '0.2'
            row.update(status=observation['status'], note=observation['note'], blockers=observation['blockers'],
                       evidence=self._copy_evidence(observation['evidence'],base), stale_reason='')
            if old_agent and row["status"] == "completed" and state["firmware"]["runnable"]:
                def run_evidence(stage):
                    return {v for d in _stage_documents(stage, self.root) if "acceptance_target" in d
                            for v in d.get("observation_sha256", {}).get("agent", [])}
                previous, current = run_evidence(old_agent), run_evidence(row)
                need(not previous or current - previous, 'Stale agent evidence requires a fresh run')
            # A newly replaced result invalidates dependent results even when the
            # host did not first submit a UI request. Old proof remains visible.
            affected=affected_stages(state, {row['id']}) - {row['id']}
            if row['id'] == 'manufacturing' and state["workflow_version"] in ("0.4", "0.5", "0.6"):
                from .workflow_bench import review_changed
                if review_changed(state, self.root):
                    affected |= affected_stages(state, {"bench"})
                from .workflow_assembly import changed
                if changed(state, self.root):
                    affected |= affected_stages(state, {"assembly"}) - {"manufacturing"}
            for child in state['stages']:
                if child['id'] in affected and applicable(child['id'],state) and child['status']!='pending':
                    child.update(status='stale',stale_reason='上游阶段导入了新结果，需要复核此阶段。')
            state.update(revision=old['revision']+1,created_at=now(),event={'kind':'host_record','stage':row['id'],'note':row['note'],'affected':sorted(affected)})
            return self._save(state)

    def _copy_evidence(self,rows,base):
        result=[]
        for item in rows:
            fields(item,['path','sha256','kind','description'],'source evidence')
            source=(base/item['path']).resolve(); need(source.is_file() and sha(source)==item['sha256'],'Source evidence missing/changed')
            name='evidence/'+item['sha256']+source.suffix.lower()
            dest=self.root/name
            if not dest.exists(): dest.write_bytes(source.read_bytes())
            need(sha(dest)==item['sha256'],'Copied evidence changed')
            result.append(dict(item,path=name))
        return result


def import_simulation(store, session_path, actor, base_revision):
    """Import one actor's actual log(s) from a checked snapshot, without editing the session."""
    import tempfile
    from .simulation import check
    state = store.load()
    need(state["revision"] == base_revision, "Revision conflict: reload before recording")
    need(actor in ("agent", "user") and state["firmware"]["runnable"], "No applicable simulation actor")
    session = read_json(session_path)
    base = session_path.resolve().parent
    report = check(session, base)
    need(report["project_id"] == state["project"]["id"] and
         report["target_pcb_checks_bound"] == (test_scope(state) == "target_pcb"),
         "Simulation project or test scope differs")
    rows = [r for r in session["observations"] if r["actor"] == actor]
    need(rows, "No actual " + actor + " observation in this session")
    stage = "agent_test" if actor == "agent" else "user_test"
    by_id = {row["id"]: row for row in state["stages"]}
    if actor == "user":
        active = [d for d in _stage_documents(by_id["agent_test"], store.root) if "acceptance_target" in d]
        need(by_id["agent_test"]["status"] == "completed" and len(active) == 1
             and active[0].get("candidate_sha256") == report["candidate_sha256"]
             and active[0].get("observation_sha256", {}).get("agent") == report["observation_sha256"]["agent"],
             "Feedback does not match the active agent run")
    passed = report[actor] == ("accepted" if actor == "user" else "passed")
    if actor == "user":
        passed = passed and report["digital_scenarios_complete"]
    kind = "agent_execution" if actor == "agent" else "user_feedback"
    proofs = [dict(p, kind=kind) for row in rows for p in row["evidence"]]
    blockers = [] if passed else ["场景未完成或存在尚未划分验证范围的模型缺口。"]
    with tempfile.TemporaryDirectory(prefix="workflow-simulation-") as tmp:
        path = Path(tmp) / "simulation-report.json"
        write_json(path, report)
        proofs.append(dict(kind="tool_execution", path=str(path), sha256=sha(path), description="版本与原始证据复核报告"))
        return store.record(dict(base_revision=base_revision, stage=stage,
                                 status="completed" if passed else "blocked",
                                 note=rows[-1]["note"], blockers=blockers, evidence=proofs), base)


def prepare(manifest,base,output):
    fields(manifest,['workflow_version','project','delivery','firmware','stages'],'workflow manifest')
    output=output.resolve(); need(not output.exists(),'Workflow output already exists')
    need(manifest['workflow_version'] in ('0.1', '0.2'),'Unsupported workflow version')
    configuration(manifest['delivery'],manifest['firmware'])
    output.mkdir(parents=True); (output/'revisions').mkdir(); (output/'evidence').mkdir()
    store=Store(output); state=deepcopy(manifest)
    state['workflow_version'] = '0.2'
    for row in state['stages']:
        row['evidence']=store._copy_evidence(row['evidence'],base)
        row['stale_reason']=''
    normalize(state)
    state.update(revision=1,created_at=now(),event={'kind':'prepared','note':'真实工程记录初始化；未执行新的EDA/构建/验收。'})
    store._save(state)
    return {'status':'workflow_prepared','revision':1,'output':str(output),'hardware_form':state['delivery']['form']}
