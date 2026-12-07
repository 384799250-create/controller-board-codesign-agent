"""Reject target-board faults, rather than accepting a working dev-board demo."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from codesign_agent.pcb_test import decode_native, native_consistency, passive_evaluation, run
from codesign_agent.production import read_json
from codesign_agent.simulation import check, prepare

ROOT=Path(__file__).resolve().parents[1]
CASE=ROOT/'examples/behavior/mixed-controller'
EVIDENCE=ROOT/'artifacts/behavior/2026-12-06-mixed-controller/pcb'


class NativeTargetPCBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native=decode_native(EVIDENCE/'final-project/pcb/PCB2.epcb2')
        cls.readback=read_json(EVIDENCE/'final-readback.json')
        cls.netlist=read_json(EVIDENCE/'release/netlist.enet')

    def setUp(self):
        self.n=deepcopy(self.native);self.r=deepcopy(self.readback);self.e=deepcopy(self.netlist)

    def inspect(self):return native_consistency(self.n,self.r,self.e)

    def test_actual_native_board_not_development_board(self):
        result=self.inspect()
        self.assertEqual((result['parts'],result['physical_pads'],result['copper_tracks'],result['vias']),(13,79,189,58))
        self.assertEqual(result['networks']['OUT_1'],['J2.1','R3.1','U1.4'])

    def test_wrong_pcb_pad_net_rejected(self):
        next(c for c in self.n['components'] if c['designator']=='J2')['pads'][0]['net']='OUT_4'
        with self.assertRaisesRegex(ValueError,'pad/net mismatch'):self.inspect()

    def test_physical_footprint_pad_moved_rejected(self):
        self.n['components'][0]['pads'][0]['x']+=10
        with self.assertRaisesRegex(ValueError,'footprint geometry'):self.inspect()

    def test_native_component_moved_with_stale_exports_rejected(self):
        self.n['components'][0]['x']+=10
        with self.assertRaisesRegex(ValueError,'component pose'):self.inspect()

    def test_native_component_device_replaced_rejected(self):
        self.n['components'][0]['device']='different-device'
        with self.assertRaisesRegex(ValueError,'component identity'):self.inspect()

    def test_native_deleted_route_rejected(self):
        self.n['lines'].pop()
        with self.assertRaisesRegex(ValueError,'track count'):self.inspect()

    def test_native_changed_route_width_rejected(self):
        self.n['lines'][0][1]['width']+=5
        with self.assertRaisesRegex(ValueError,'route geometry'):self.inspect()

    def test_native_changed_route_network_rejected(self):
        self.n['lines'][0][1]['netName']='GND'
        with self.assertRaisesRegex(ValueError,'route net/layer'):self.inspect()

    def test_native_changed_via_rejected(self):
        self.n['vias'][0][1]['holeDiameter']+=4
        with self.assertRaisesRegex(ValueError,'via differs'):self.inspect()

    def test_native_outline_changed_rejected(self):
        self.n['outlines'][0]['path'][2]='ARC'
        with self.assertRaisesRegex(ValueError,'PCB outline'):self.inspect()

    def test_native_copper_pour_changed_rejected(self):
        self.n['pours'][0]['netName']='VDD33'
        with self.assertRaisesRegex(ValueError,'copper pour differs'):self.inspect()

    def test_native_footprint_hole_changed_rejected(self):
        next(c for c in self.n['components'] if c['designator']=='J2')['pads'][0]['hole']['width']+=4
        with self.assertRaisesRegex(ValueError,'hole/readback'):self.inspect()

    def test_old_reopened_readback_cannot_be_used_for_newer_native_routes(self):
        self.r=read_json(EVIDENCE/'reopened-readback.json')
        with self.assertRaisesRegex(ValueError,'track count'):self.inspect()

    def test_failed_drc_not_hidden_by_passed_label(self):
        self.r['drc']['failedItems']=1
        with self.assertRaisesRegex(ValueError,'DRC evidence'):self.inspect()

    def test_passive_calculation_uses_actual_pcb_values_and_topology(self):
        result=passive_evaluation(self.e)
        self.assertAlmostEqual(result['en_rc']['tau_ms'],10)
        self.assertAlmostEqual(result['en_rc']['t90_ms'],23.02585093)
        self.assertEqual(result['electrical_acceptance'].split(';')[0],'pending')
        next(c for c in self.e['components'].values() if c['props']['Designator']=='R1')['props']['Value']='1kΩ'
        with self.assertRaisesRegex(ValueError,'actual component value'):passive_evaluation(self.e)

    def test_wrong_en_capacitor_network_rejected(self):
        c=next(c for c in self.e['components'].values() if c['props']['Designator']=='C3')
        next(iter(c['pinInfoMap'].values()))['net']='OUT_1'
        with self.assertRaisesRegex(ValueError,'passive topology'):passive_evaluation(self.e)


class TargetBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:import shapely
        except ImportError as error:raise unittest.SkipTest('PCB CAM checks require shapely') from error
        cls.temp=tempfile.TemporaryDirectory(prefix='target-pcb-')
        cls.base=Path(cls.temp.name)
        spec=importlib.util.spec_from_file_location('pcb_target_case',CASE/'pcb-test/prepare.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.make(EVIDENCE.parent,cls.base/'staging')
        cls.candidate=read_json(cls.base/'staging/candidate.json')
        prepare(cls.candidate,cls.base/'staging',cls.base/'snapshot')

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_target_pcb_bindings_do_not_inherit_legacy_runtime_or_user_pass(self):
        report=check(read_json(self.base/'snapshot/session.json'),self.base/'snapshot')
        self.assertEqual(report['acceptance_target'],'jlc_generated_pcb_with_separate_checks')
        self.assertTrue(report['target_pcb_checks_bound'])
        self.assertEqual((report['agent'],report['user']),('not_run','pending'))
        self.assertFalse(report['ready_for_pcb_finalization_from_simulation_records'])

    def test_report_from_different_board_cannot_be_rebound(self):
        candidate=deepcopy(self.candidate)
        row=next(r for r in candidate['files'] if r['id']=='pcb_readback');row['sha256']='0'*64
        with self.assertRaises(ValueError):prepare(candidate,self.base/'staging',self.base/'stale')

    def test_actual_pcb_resistor_cannot_be_dropped_from_simulator(self):
        candidate=deepcopy(self.candidate)
        del candidate['pcb_test']['modeled_resistors']['R3']
        with self.assertRaisesRegex(ValueError,'resistors cannot be omitted'):
            prepare(candidate,self.base/'staging',self.base/'missing-resistor')

    def test_pcb_resistor_wrong_value_rejected_after_hash_refresh(self):
        candidate=deepcopy(self.candidate);row=next(r for r in candidate['files'] if r['id']=='diagram')
        diagram=read_json(Path(row['path']));next(p for p in diagram['parts'] if p['id']=='pcb_R3')['attrs']['value']='1000'
        path=self.base/'wrong-resistor.json';path.write_text(json.dumps(diagram),encoding='utf-8')
        row.update(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'resistor/model value'):
            prepare(candidate,self.base/'staging',self.base/'wrong-resistor')

    def test_pcb_connector_map_cannot_short_outputs(self):
        candidate=deepcopy(self.candidate);candidate['pcb_test']['terminal_map']['J2.1']='fixture:CH2'
        with self.assertRaisesRegex(ValueError,'open net|shorts different'):
            prepare(candidate,self.base/'staging',self.base/'shorted')

    def test_declared_gpio_cannot_disagree_with_physical_pad_alias(self):
        candidate=deepcopy(self.candidate)
        candidate['pcb_test']['terminal_map']['U1.4']='fixture:CH1'
        # Electrically on the same ideal net, but not the claimed MCU terminal.
        with self.assertRaisesRegex(ValueError,'physical pad is not mapped'):
            prepare(candidate,self.base/'staging',self.base/'wrong-mcu-alias')

    def test_blank_pcb_pin_name_needs_actual_schematic_alias_reference(self):
        candidate=deepcopy(self.candidate)
        candidate['target']['eda_pin_names']['GPIO4']='IO5'
        with self.assertRaisesRegex(ValueError,'pin/net differs'):
            prepare(candidate,self.base/'staging',self.base/'wrong-pin-name')

    def test_actual_copper_bridge_detects_short_even_with_refreshed_archive_hash(self):
        manifest=read_json(self.base/'staging/pcb-test-manifest.json')
        local=self.base/'short-copper';local.mkdir()
        for row in manifest['files']:
            if row['role'] not in ('fabrication','gerber'):continue
            source=Path(row['path']);target=local/source.name
            with zipfile.ZipFile(source) as original,zipfile.ZipFile(target,'x') as dest:
                for name in original.namelist():
                    raw=original.read(name)
                    if row['role']=='fabrication' and name=='Gerber_TopLayer.GTL':
                        actual_readback=read_json(EVIDENCE/'final-readback.json')
                        c=next(c for c in actual_readback['components'] if c['designator']=='J2')
                        pads={p['number']:p for p in c['pads']}
                        coords=[(round(pads[n]['x']*.0254*1e5),round(pads[n]['y']*.0254*1e5)) for n in ('1','2')]
                        bridge=f'%ADD999C,0.254*%\nD999*\nX{coords[0][0]}Y{coords[0][1]}D02*\nX{coords[1][0]}Y{coords[1][1]}D01*\n'
                        raw=raw.replace(b'M02*',bridge.encode()+b'M02*')
                    dest.writestr(name,raw)
            row.update(path=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'short between'):
            run(manifest,self.base/'staging',self.base/'bad-short')

    def test_removed_actual_copper_fails_cam_even_if_file_hash_is_updated(self):
        manifest=read_json(self.base/'staging/pcb-test-manifest.json')
        local=self.base/'broken-copper';local.mkdir()
        for row in manifest['files']:
            if row['role'] not in ('fabrication','gerber'):continue
            source=Path(row['path']);target=local/source.name
            with zipfile.ZipFile(source) as original,zipfile.ZipFile(target,'x') as dest:
                for name in original.namelist():
                    raw=original.read(name)
                    if row['role']=='fabrication' and name=='Gerber_TopLayer.GTL':
                        text=raw.decode();a=text.index('G04 Track Start*');b=text.index('G04 Track End*');raw=(text[:a]+text[b:]).encode()
                    dest.writestr(name,raw)
            row.update(path=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'open network|short between'):
            run(manifest,self.base/'staging',self.base/'bad-cam')


if __name__=='__main__':unittest.main()
