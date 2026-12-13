"""Rebind only the reviewed 1-up JLC engineering proposal to the revised product."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from codesign_agent.production import check, need, prepare, read_json, sha

BASE = ROOT / 'artifacts/behavior/2026-12-06-production-review/review-request/review-current.json'


def make(artifacts, output):
    old = read_json(BASE)
    check(old, BASE.parent)
    candidate = deepcopy(old['candidate'])
    candidate['revision'] = 'mixed-r02-carrier-engineering-review'
    candidate['issues'] = []  # production.prepare must carry every prior open question.
    mfg = artifacts / 'manufacturing'
    panel = mfg / 'carrier'
    pcb = read_json(artifacts / 'pcb-check/pcb-test-report.json')
    board = read_json(mfg / 'board-review.json')
    geometry = read_json(panel / 'geometry-check.json')
    plan = read_json(panel / 'panel-plan.json')
    bom = read_json(mfg / 'jlc-bom/preparation-report.json')
    need(geometry['original_fabrication_sha256'] == plan['source_fabrication_sha256']
         == pcb['source_files_sha256']['fabrication'] == sha(artifacts / 'pcb/release/fabrication.zip'),
         'Carrier geometry was built for a different product')
    need(board['source_project_sha256'] == pcb['source_files_sha256']['pcb_native']
         == sha(artifacts / 'project/pcb/PCB2.epcb2'), 'Wrong product PCB')
    need(geometry['translation_mm'] == candidate['coordinate_frame']['translation_mm']
         and plan['translation_mm'] == geometry['translation_mm'] and not geometry['manufacturing_release']
         and geometry['preserved_components'] == 13 and geometry['preserved_pth_holes'] == 70,
         'Incorrect carrier basis')
    need(bom['components_per_board'] == 13 and bom['smd_components'] == 10 and bom['tht_components'] == 3,
         'Unexpected assembly scope')
    for name in ('bom-utf8.tsv', 'placement-utf8.tsv'):
        need(sha(artifacts / 'pcb/release' / name) in bom['source_files_sha256'].values(),
             'Stale assembly export: ' + name)
    for row in candidate['files']:
        name = row['name']
        if row['role'] == 'bom':
            file = mfg / 'jlc-bom' / name
            expected = bom['output_files_sha256'][name]
        elif row['role'] == 'panel_drawing':
            file = mfg / 'drawings' / name
            # Nominal outline/drawing can only be reused if the mechanical plan is identical.
            previous = next(r for r in old['candidate']['files'] if r['id'] == 'carrier_plan')
            prior = read_json(BASE.parent / previous['path'])
            prior['source_fabrication_sha256'] = plan['source_fabrication_sha256']
            need(prior == plan, 'Mechanical proposal changed')
            expected = row['sha256']
        else:
            file = panel / 'review-cam' / name if row['role'] == 'fabrication' else panel / name
            expected = geometry['review_files_sha256'][file.relative_to(panel).as_posix()]
        need(sha(file) == expected, 'Changed carrier evidence: ' + name)
        row.update(path=str(file.resolve()), sha256=expected)
    result = prepare(candidate, artifacts, output, BASE)
    diff = result['change_comparison']
    need(not diff['semantic_bom_cpl_changed'] and not diff['prior_approvals_reusable']
         and any(r['id'] == 'cam_Gerber_TopLayer' for r in diff['files'])
         and not result['accepted_checks'] and not result['release_eligible_from_records']
         and {'issue_D01', 'issue_D02', 'issue_D03', 'issue_D04'} <= {r['id'] for r in result['blockers']},
         'Expected changed copper, unchanged placements and fresh unresolved review')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = make(args.artifacts, args.output)
    print(report['status'], report['candidate_sha256'], [f['id'] for f in report['change_comparison']['files']])
