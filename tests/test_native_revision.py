"""Replay actual JLCEDA changes and reject stale/incorrect design evidence."""
from copy import deepcopy
import contextlib
import io
import shutil
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest

from codesign_agent.__main__ import main
from codesign_agent.eda_runner import EdaError
from codesign_agent.simulation import inspect, check as check_simulation
from codesign_agent.logic_firmware import logic_header
from codesign_agent.logic_image import merge, verify_application, verify_merged
from codesign_agent.native_revision import (MODEL, PCB, SCH, check_manifest, check_pcb, check_schematic,
    document, project_ids, revision_plans, route_plan, schematic_edits, tree_hashes, verify_export)
from codesign_agent.pcb_test import decode_native, native_consistency
from codesign_agent.production import read_json, sha, write_json
from codesign_agent.revise import check_tables, revise

ROOT = Path(__file__).resolve().parents[1]
ARC = ROOT / 'artifacts/behavior/2026-12-13-native-revision'
SOURCE = ARC / 'source-project'
FINAL = ARC / 'project'
HISTORY = ROOT / 'artifacts/behavior/2026-12-06-mixed-controller'
BEFORE = ROOT / 'examples/behavior/mixed-controller/design.json'
CASE = ROOT / 'examples/behavior/native-revision'
MANIFEST = next(SOURCE.glob('*.eprj3')).name
IDS = project_ids(SOURCE / MANIFEST)


class NativeRevision(unittest.TestCase):
    def setUp(self):
        self.base = read_json(BEFORE)
        self.new = read_json(CASE / 'design.json')
        self.before, self.after, self.diff = revision_plans(self.base, self.new, pcb=True)

    def test_external_wiring_and_uart_blocked_before_starting_editor(self):
        for problem in ('contact', 'uart', 'supply', 'unchanged'):
            data = deepcopy(self.new)
            if problem == 'contact':
                for p in data['pins']:
                    if p['id'] in ('contact_1', 'contact_2'):
                        p['name'] = '2' if p['name'] == '1' else '1'
            elif problem == 'uart':
                next(f for f in data['facts'] if f['id'] == 'uart_tx_gpio')['value'] = 17
            elif problem == 'supply':
                next(f for f in data['facts'] if f['id'] == 'capacity_ma')['value'] = 700
            else:
                data = self.base
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / 'candidate'
                with self.assertRaises(ValueError):
                    revise(self.base, data, SOURCE / MANIFEST, 'no-editor', target, pcb=True)
                self.assertFalse(target.exists())

    def test_original_project_is_never_an_output(self):
        with self.assertRaisesRegex(ValueError, 'inside the source'):
            revise(self.base, self.new, SOURCE / MANIFEST, 'no-editor', SOURCE / 'copy', pcb=True)

    def test_actual_evidence_matches_locked_source_and_expected_edit(self):
        report = read_json(ARC / 'revision-report.json')
        self.assertEqual(tree_hashes(SOURCE), report['source_sha256'])
        self.assertEqual(tree_hashes(FINAL), report['project_sha256'])
        check_manifest(SOURCE / MANIFEST, FINAL / MANIFEST, IDS, True)
        self.assertEqual(report['status'], 'board_revised')
        self.assertEqual((report['user'], report['production'], report['physical']), ('pending','blocked','not_run'))
        self.assertTrue(all(s['closed'] for s in report['sessions']))
        self.assertEqual(report['eco_drc_before_route']['state'], 'failed')
        self.assertEqual(report['checks']['cam']['status'], 'passed')
        self.assertEqual(self.diff['contact_changes'], [])

    def test_schematic_annotations_and_single_pin_wires(self):
        src = document(SOURCE/SCH, 'SCH_PAGE', IDS['pageId'])
        out = document(FINAL/SCH, 'SCH_PAGE', IDS['pageId'])
        pins = read_json(ARC/'readback-006-before-sch.json')['pins']
        edits = schematic_edits(src, pins, self.before, self.after)
        texts = check_schematic(src, out, edits)
        note, = [v for v in texts if v['content'].startswith('TEST NOTE')]
        self.assertEqual((note['x'], note['y']), (140, 695))
        out['TEXT', note['id']]['x'] += 1
        with self.assertRaisesRegex(ValueError, 'Unplanned'):
            check_schematic(src, out, edits)
        src['WIRE', edits['wires'][0]['wire']]['locked'] = True
        with self.assertRaisesRegex(ValueError, 'locked'):
            schematic_edits(src, pins, self.before, self.after)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            schematic_edits(src, pins + pins, self.before, self.after)

    def test_refused_input_cannot_write_a_change_report_inside_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'
            shutil.copytree(SOURCE, source)
            data = deepcopy(self.new)
            next(f for f in data['facts'] if f['id'] == 'uart_tx_gpio')['value'] = 17
            write_json(root / 'wrong.json', data)
            output = source / 'rejected'
            with contextlib.redirect_stderr(io.StringIO()):
                result = main(['revise', str(root/'wrong.json'), '--baseline', str(BEFORE),
                               '--project', str(source/MANIFEST), '--cli', 'none', '--output', str(output)])
            self.assertEqual(result, 2)
            self.assertFalse(output.exists())
            (source/'personal.txt').write_text('not a native document')
            with self.assertRaisesRegex(ValueError, 'only the nine'):
                revise(self.base, self.new, source/MANIFEST, 'none', root/'result')
            self.assertFalse((root/'result').exists())

    def test_failure_after_open_closes_only_own_session(self):
        with tempfile.TemporaryDirectory() as tmp, patch('codesign_agent.revise.Client') as client:
            target = Path(tmp) / 'candidate'
            api = client.return_value
            api.call.side_effect = [{'sessionId':'own', 'path':str(target/'project'/MANIFEST), 'headless':True}, True]
            api.wait.side_effect = EdaError('not ready')
            with self.assertRaisesRegex(EdaError, 'not ready'):
                revise(self.base, self.new, SOURCE/MANIFEST, 'none', target)
            api.call.assert_called_with('close-baseline', ['session','close','--session','own','--destroy','true'])
            failed = read_json(target/'revision-report.json')
            self.assertEqual(failed['status'], 'failed')
            self.assertTrue(failed['checks']['original_unchanged'] and failed['sessions'][0]['closed'])

    def test_schematic_only_keeps_pcb_bytes_but_invalidates_downstream(self):
        report = read_json(ARC/'schematic-only-report.json')
        self.assertEqual(report['status'], 'schematic_revised_pcb_stale')
        self.assertEqual(report['source_sha256'], tree_hashes(SOURCE))
        diff = {k for k,v in report['project_sha256'].items() if v != report['source_sha256'][k]}
        self.assertEqual(diff, {MANIFEST, SCH})
        self.assertEqual([report[k] for k in ('pcb','firmware','simulation','user','production','physical')],
                         ['stale','rebuild_required','not_run','pending','blocked','not_run'])
        self.assertNotIn('cam', report['checks'])

    def test_only_reviewed_routing_and_unlock_is_never_allowed(self):
        old = document(SOURCE/PCB,'PCB',IDS['pcbId'])
        new = document(FINAL/PCB,'PCB',IDS['pcbId'])
        components = {c['designator']:c for c in read_json(ARC/'pcb/before-editor.json')['components']}
        j2 = 'COMPONENT', components['J2']['id']
        u1 = components['U1']['id']
        edits = route_plan(old)
        delta = check_pcb(old, new, edits, u1)
        self.assertEqual(delta, read_json(ARC/'revision-report.json')['copper_delta'])
        self.assertEqual(delta['locked_components'], [j2[1]])
        self.assertEqual([len(delta['removed']),len(delta['added']),delta['retained_tracks']], [6,5,183])
        rule = next(k for k in new if k[0] == 'RULE' and new[k])
        for key, field, value in [(j2, 'locked', False), (j2,'x',1001), (rule, 'extra', True),
                                  (('LINE',delta['added'][0]),'width',8),
                                  (('LINE',delta['added'][0]),'endX',1001)]:
            data = deepcopy(new)
            data[key][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_pcb(old, data, edits, u1)
        old[j2]['x'] += 1
        with self.assertRaisesRegex(ValueError, 'Unreviewed source PCB layout'):
            route_plan(old)

    def test_known_four_stubs_require_verified_geometry_pad_and_live_tracks(self):
        raw = read_json(ARC/'pcb/final-editor.json')
        reviewed = read_json(ARC/'pcb/final-readback.json')
        self.assertEqual(reviewed, dict(raw, reopen_profile='mixed-4.1.126-pad-stubs'))
        native = decode_native(FINAL/PCB)
        netlist = read_json(ARC/'pcb/release/netlist.enet')
        with self.assertRaisesRegex(ValueError, 'track count'):
            native_consistency(native, raw, netlist)
        summary = native_consistency(native, reviewed, netlist)
        self.assertEqual((summary['editor_tracks'], summary['copper_tracks']), (184,188))
        stubs = summary['native_only_pad_stubs']
        self.assertEqual([r['pad'] for r in stubs], ['R3.1','R4.1','R5.1','R6.1'])
        for what in ('geometry','pad','track','duplicate','drc'):
            n,rb = deepcopy(native),deepcopy(reviewed)
            if what == 'geometry':
                dict(n['lines'])[stubs[0]['id']]['startY'] += .01
            elif what == 'pad':
                pads = next(c for c in n['components'] if c['designator']=='R3')['pads']
                next(p for p in pads if p['number']=='1')['net'] = 'GND'
            elif what == 'track':
                rb['lines'] = [v for v in rb['lines'] if v['id'] != stubs[0]['adjacent'][0]]
            elif what == 'duplicate':
                rb['lines'].append(rb['lines'][0])
            else:
                rb['drc']['violations'].append({'message':'unexpected violation'})
            with self.subTest(what=what), self.assertRaises(ValueError):
                native_consistency(n, rb, netlist)

    def test_native_bom_placement_and_full_netlist(self):
        parts = verify_export(read_json(ARC/'exports/netlist.enet'), self.after)
        pcb = verify_export(read_json(ARC/'pcb/release/netlist.enet'), self.after, pcb=True)
        self.assertEqual(parts, pcb)
        self.assertEqual(len({v['Supplier Part'] for v in parts.values()}), 6)
        self.assertEqual(parts['J2']['Supplier Part'], 'C492403')
        self.assertEqual(parts['J2']['Unique ID'], 'gge3')
        board = read_json(ARC/'pcb/final-editor.json')['components']
        for filename in ('bom.tsv','placement.tsv'):
            self.assertEqual(sha(ARC/'pcb/release'/filename),sha(ARC/'pcb/before'/filename))
        check_tables(ARC/'pcb/release', parts, board)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for filename in ('bom-utf8.tsv','placement-utf8.tsv','bom.tsv','placement.tsv'):
                shutil.copyfile(ARC/'pcb/release'/filename, root/filename)
            for name, old, new in [('bom','C492403','C492404'),('placement','25.4mm','25.6mm')]:
                text = (ARC/'pcb/release'/(name+'-utf8.tsv')).read_bytes().decode('utf-8-sig')
                self.assertIn(old, text)
                changed = text.replace(old, new, 1)
                (root/(name+'-utf8.tsv')).write_bytes(changed.encode('utf-8-sig'))
                (root/(name+'.tsv')).write_bytes(changed.encode('utf-16'))
                with self.subTest(name=name), self.assertRaises(ValueError):
                    check_tables(root, parts, board)
                for suffix in ('-utf8.tsv','.tsv'):
                    shutil.copyfile(ARC/'pcb/release'/(name+suffix), root/(name+suffix))

    def test_firmware_header_requires_new_netlist_and_permission(self):
        def generate(data, filename):
            return logic_header(data, model=MODEL, reference='logic4_reference', baseline=self.base,
                                exported=read_json(filename) if filename else None)
        current = ARC/'exports/netlist.enet'
        header, pins, _ = generate(self.new, current)
        self.assertEqual(header, (CASE/'firmware/src/board_config.h').read_text(encoding='utf-8'))
        self.assertEqual(pins, [6,5,4,7])
        for bad in (None, HISTORY/'generated/exports/netlist.enet'):
            with self.assertRaises(ValueError):
                generate(self.new, bad)
        self.new['workflow']['reference_modification'] = 'unspecified'
        with self.assertRaises(ValueError):
            generate(self.new, current)

    def test_old_firmware_and_mixed_elf_bin_pairs_fail(self):
        old = HISTORY/'compiled'
        new = ARC/'build/compiled'
        e1,e2 = [(p/'firmware.elf').read_bytes() for p in (old,new)]
        a1,a2 = [(p/'firmware.bin').read_bytes() for p in (old,new)]
        self.assertEqual(verify_application(e1,a1,[4,5,6,7])['version'], '0.3.0')
        img, details = merge(new,[6,5,4,7])
        self.assertEqual(details, read_json(CASE/'ready/project/merge-map.json'))
        self.assertEqual(img, (CASE/'ready/project/firmware-merged.bin').read_bytes())
        self.assertEqual(verify_merged(e2,img,[6,5,4,7])['version'], '0.3.1')
        for elf,app in ((e1,a2),(e2,a1),(e1,a1),(e2,a2[:-1]),(e2[:80],a2)):
            with self.assertRaises(ValueError):
                verify_application(elf,app,[6,5,4,7])
        for i in (0x43,0x7000,0x8002,0x8062,0x9700,0x11000):
            bad = bytearray(img)
            bad[i] ^= 1
            with self.subTest(offset=hex(i)), self.assertRaises(ValueError):
                verify_merged(e2,bad,[6,5,4,7])

    def test_refreshed_file_hashes_cannot_hide_cross_revision_mistakes(self):
        ready = CASE/'ready'
        original = read_json(ready/'session.json')
        result = check_simulation(original, ready)
        self.assertEqual((result['agent'],result['user']),('passed','pending'))
        self.assertFalse(result['ready_for_pcb_finalization_from_simulation_records'])
        previous = BEFORE.parent/'pcb-test/ready/project'
        for problem in ('led','button','profile','memory','metadata','source','project','elf','old_pair'):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as tmp:
                candidate = deepcopy(original['candidate'])
                files = {f['name']:f for f in candidate['files']}
                for row in files.values():
                    row['path'] = str(ready/row['path'])
                def replace(name, path):
                    files[name].update(path=str(path), sha256=sha(path))
                if problem in ('led','button','memory','metadata','profile'):
                    name = {'profile':'board-test/pcb-test-report.json',
                            'metadata':'merge-map.json'}.get(problem,'diagram.json')
                    data = read_json(ready/'project'/name)
                    if problem=='led':
                        next(w for w in data['connections'] if w[1]=='r1:1')[0] = 'esp:4'
                    elif problem=='button':
                        next(w for w in data['connections'] if w[0]=='btn3:1.l')[1] = 'fixture:SET2'
                    elif problem=='memory':
                        next(part for part in data['parts'] if part['id']=='esp')['attrs']['flashSize']='16'
                    elif problem=='metadata':
                        data['outputs'] = [4,5,6,7]
                    else:
                        data['profile']='unreviewed'
                    path = Path(tmp)/'replacement.json'
                    write_json(path, data)
                    replace(name,path)
                elif problem in ('source','project'):
                    name = 'firmware-source/src/board_config.h' if problem=='source' else 'hardware/jlc-project/'+SCH
                    replace(name, previous/name)
                else:
                    replace('firmware.elf',previous/'firmware.elf')
                    if problem=='old_pair':
                        replace('firmware-merged.bin',previous/'firmware-merged.bin')
                with self.assertRaises(ValueError):
                    inspect(candidate,ready,external=True)

    def test_manufacturing_candidate_is_independent_of_prior_review(self):
        from codesign_agent.production import check
        root = ARC/'manufacturing/review'
        report = check(read_json(root/'review.json'),root)
        self.assertEqual(report,read_json(root/'production-report.json'))
        self.assertFalse(report['change_comparison']['semantic_bom_cpl_changed'])
        self.assertFalse(report['change_comparison']['prior_approvals_reusable'])
        self.assertEqual(report['accepted_checks'],[])
        self.assertEqual((report['parts'],report['placements'],len(report['blockers'])),(13,13,10))
        self.assertTrue({'issue_D01','issue_D02','issue_D03','issue_D04'} <= {b['id'] for b in report['blockers']})
        self.assertFalse(report['release_eligible_from_records'])
