"""One-command offline replay. Does not launch EDA, Wokwi, production or hardware."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

CASE = Path(__file__).resolve().parent
ROOT = CASE.parents[2]
ARC = ROOT / 'artifacts/behavior/2026-12-13-native-revision'
sys.path.insert(0, str(ROOT))
from codesign_agent.logic_firmware import logic_header
from codesign_agent.logic_image import merge
from codesign_agent.native_revision import (MODEL, PCB, SCH, check_files, check_manifest, check_pcb,
    check_schematic, document, project_ids, revision_plans, route_plan, schematic_edits, tree_hashes, verify_export)
from codesign_agent.production import check as review, need, read_json, sha
from codesign_agent.revise import check_tables
from codesign_agent.simulation import check


def replay(arc=ARC):
    ready = CASE / 'ready'
    data = read_json(ready/'session.json')
    sim = check(data, ready)
    need(sim == read_json(ready/'simulation-report.json') and (sim['agent'],sim['user']) == ('passed','pending')
         and not sim['ready_for_pcb_finalization_from_simulation_records'], 'Invalid simulation evidence')
    project = ready/'project'
    report = read_json(project/'hardware/revision-report.json')
    original = arc/'source-project'
    final = project/'hardware/jlc-project'
    name = report['manifest']
    ids = project_ids(original/name)
    need(ids == project_ids(final/name) == report['documents'], 'Wrong document identities')
    for folder, field in ((original,'source_sha256'),(final,'project_sha256')):
        hashes = tree_hashes(folder)
        check_files(folder/name, hashes)
        need(report[field] == hashes, 'Saved project bytes differ')
    need({k for k,v in report['project_sha256'].items() if v != report['source_sha256'][k]}
         == {name,SCH,PCB}, 'Unplanned file changed')
    check_manifest(original/name, final/name, ids, True)
    base = read_json(project/'hardware/baseline.json')
    spec = read_json(CASE/'design.json')
    need(base == read_json(CASE.parent/'mixed-controller/design.json')
         and spec == read_json(project/'design.json'), 'Source design differs')
    before, after, diff = revision_plans(base,spec,pcb=True)
    need(not diff['contact_changes'], 'External contacts changed')
    src = document(original/SCH,'SCH_PAGE',ids['pageId'])
    old = read_json(arc/'readback-006-before-sch.json')
    new = read_json(arc/'readback-026-reopened-sch.json')
    edits = schematic_edits(src, old['pins'], before, after)
    texts = check_schematic(src,document(final/SCH,'SCH_PAGE',ids['pageId']),edits)
    need(edits == report['edits'] and texts == report['retained_texts']
         and any(t['content']=='TEST NOTE / HOLD J2 ORDER / REV A' for t in texts),
         'Wrong edit or missing annotation')
    expected = [dict(t,content=edits['caption']['to']) if t['id']==edits['caption']['id'] else t for t in old['texts']]
    need(new['texts']==expected and new['pins']==old['pins']
         and all(r['passed'] is True and not r['drc'] for r in (old,new)), 'Reopened sheet differs')
    native = document(original/PCB,'PCB',ids['pcbId'])
    board = document(final/PCB,'PCB',ids['pcbId'])
    rb = read_json(project/'board-test/final-readback.json')
    components = {c['designator']:c for c in rb['components']}
    delta = check_pcb(native,board,route_plan(native),components['U1']['id'])
    need(delta == report['copper_delta'] and components['J2']['locked'] is True
         and components['J2']['id'] in delta['locked_components'], 'Lost J2 lock or incorrect copper change')
    need(read_json(arc/'readback-027-reopened-pcb.json')=={'drc':rb['drc'],'tracks':len(rb['lines'])}
         and report['checks']['original_unchanged'] and all(s['closed'] for s in report['sessions']),
         'Incomplete reopen or cleanup')
    exported = read_json(project/'board-test/source-schematic.enet')
    parts = verify_export(exported,after)
    need(parts == verify_export(read_json(project/'netlist.enet'),after,pcb=True) == report['parts'],
         'Netlist or material identity changed')
    header, outputs, _ = logic_header(spec, model=MODEL, reference='logic4_reference',
        baseline=base, exported=exported)
    need((CASE/'firmware/src/board_config.h').read_text(encoding='utf-8')==header, 'Stale source header')
    hashes = read_json(project/'build-source-hashes.json')
    for key, value in hashes.items():
        need(sha(CASE/'firmware'/key)==value==sha(project/'firmware-source'/key), 'Source mismatch: '+key)
    ctx = read_json(ready/'evidence/0-3.json')
    need(ctx['candidate_sha256'] == sim['candidate_sha256'] and
         ctx['pcb_report_sha256']==sha(project/'board-test/pcb-test-report.json')
         and ctx['local_wasm_sha256']==sha(project/'uart-fixture.chip.wasm')
         and all(sha(project/k)==v for k,v in ctx['uploaded_sha256'].items()), 'Run inputs differ')
    return {'status':'offline_replay_passed','candidate':sim['candidate_sha256'],
            'gpio':outputs,'j2_lock':components['J2']['locked'],'retained_tracks':delta['retained_tracks'],
            'native_tracks':report['checks']['reopened_pcb']['copper_tracks'],'editor_tracks':len(rb['lines']),
            'firmware':read_json(project/'merge-map.json')['version'],'agent_record':sim['agent'],
            'user':sim['user'],'production':report['production'],'physical':report['physical'],
            'new_eda_or_wokwi_run':False}


def full_replay(summary, arc=ARC):
    from codesign_agent.pcb_test import run
    from compare_cam import compare, panel
    project = CASE/'ready/project'
    report = read_json(arc/'revision-report.json')
    need(tree_hashes(arc/'project') == report['project_sha256']
         and read_json(project/'hardware/revision-report.json') == report, 'Archived project differs')
    parts = report['parts']
    for folder, name in (('before','before'),('release','final')):
        readback = read_json(arc/'pcb'/(name+'-editor.json'))
        check_tables(arc/'pcb'/folder,parts,readback['components'])
        need(dict(readback,reopen_profile='mixed-4.1.126-pad-stubs') ==
             read_json(arc/'pcb'/(name+'-readback.json')), 'Unexplained editor readback change')
    for f in ('bom.tsv','placement.tsv'):
        need(sha(arc/'pcb/before'/f)==sha(arc/'pcb/release'/f), 'Native BOM or CPL changed')
    check_tables(arc/'exports',parts)
    env = read_json(arc/'build/build-environment.json')
    compiled = arc/'build/compiled'
    need(tree_hashes(compiled)==env['output_files_sha256'], 'Build outputs changed')
    image, details = merge(compiled,summary['gpio'])
    need(image==(project/'firmware-merged.bin').read_bytes() and details==read_json(project/'merge-map.json'),
         'Rebuilt merge differs')
    with tempfile.TemporaryDirectory(prefix='board-replay-') as tmp:
        pcb = run(read_json(arc/'pcb-test-manifest.json'),arc,Path(tmp)/'new')
        need(pcb==read_json(arc/'pcb-check/pcb-test-report.json')==
             read_json(project/'board-test/pcb-test-report.json'), 'Recomputed PCB evidence differs')
    mfg = arc/'manufacturing'
    carrier = mfg/'carrier'
    result = panel.verify(arc,read_json(carrier/'panel-plan.json'),carrier)
    need(result['original_fabrication_sha256']==pcb['source_files_sha256']['fabrication']
         and result['review_files_sha256']==read_json(carrier/'geometry-check.json')['review_files_sha256'],
         'Carrier geometry or bytes differ')
    path = mfg/'review/review.json'
    production = review(read_json(path),path.parent)
    need(production==read_json(path.parent/'production-report.json') and production['status']=='blocked'
         and not production['accepted_checks'] and not production['change_comparison']['semantic_bom_cpl_changed'],
         'Unexpected manufacturing gate')
    delta = compare(path)
    changed = [r for r in delta['files'] if r.get('delta_mm2',0)>1e-7]
    need(len(changed)==1 and changed[0]['name']=='Gerber_TopLayer.GTL' and
         abs(changed[0]['delta_mm2']-9.353826892686007)<1e-7, 'Unexpected changed artwork')
    summary.update(cam_nets=pcb['cam_connectivity']['nets'],contacts=pcb['cam_connectivity']['connected_contacts'],
                   holes=pcb['cam_connectivity']['plated_holes'],carrier_files=len(production['files']),
                   changed_layer=changed[0]['name'],manufacturing_blockers=len(production['blockers']))
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full',action='store_true',help='Recompute CAM and carrier review (full repository, Shapely)')
    args = parser.parse_args()
    result = replay()
    if args.full:
        full_replay(result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
