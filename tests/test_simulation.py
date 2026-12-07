"""Simulation records are independent from user, factory and physical approval."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from codesign_agent.simulation import check, fingerprint, inspect, observe, prepare

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / 'examples/behavior/mixed-controller/simulation'


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='codesign-simulation-')
        cls.base = Path(cls.temp.name)
        cls.stage = cls.base / 'stage'
        result = subprocess.run([sys.executable, str(CASE / 'prepare.py'), '--artifacts',
            str(ROOT / 'artifacts/behavior/2026-12-06-mixed-controller'), '--output', str(cls.stage)],
            capture_output=True, encoding='utf-8')
        if result.returncode:
            cls.temp.cleanup(); raise RuntimeError(result.stdout + result.stderr)
        cls.candidate = json.loads((cls.stage / 'candidate.json').read_text(encoding='utf-8'))

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def setUp(self):
        self.local = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(self.local.cleanup)
        self.out = Path(self.local.name) / 'session'
        self.c = deepcopy(self.candidate)

    def session(self):
        prepare(self.c, self.stage, self.out)
        return json.loads((self.out / 'session.json').read_text(encoding='utf-8'))

    def observation(self, session, actor='agent', source_kind=None):
        proof = Path(self.local.name) / (actor + '.txt')
        proof.write_text('SYNTHETIC SOFTWARE TEST ' + actor, encoding='utf-8')
        return {'actor':actor, 'source_kind': source_kind or ('agent_execution' if actor=='agent' else 'actual_user_feedback'),
                'candidate_sha256':session['candidate_sha256'], 'participant':'software test only',
                'observed_at':'2026-12-06T23:00:00+08:00', 'note':'Synthetic record, no Wokwi/user acceptance claimed',
                'results':{s['id']:'passed' for s in self.c['scenarios']},
                'evidence':[{'path':str(proof),'sha256':hashlib.sha256(proof.read_bytes()).hexdigest(),
                             'description':'Synthetic test evidence'}]}

    def test_fresh_package_pending_and_independent_factory_physical(self):
        record = self.session(); report = check(record, self.out)
        self.assertEqual(report['agent'], 'not_run'); self.assertEqual(report['user'], 'pending')
        self.assertFalse(report['ready_for_pcb_finalization_from_simulation_records'])
        self.assertEqual(report['factory_approval'], 'not_evaluated')
        self.assertEqual(report['physical_board'], 'not_evaluated')
        self.assertEqual(len(report['uncovered_components']),11)
        self.assertTrue((self.out/'project/hardware/jlc-project/pcb/PCB2.epcb2').is_file())
        self.assertTrue((self.out/'project/hardware/jlc-project/sch/Schematic1/P1.esch2').is_file())
        with self.assertRaises(FileExistsError): prepare(self.c, self.stage, self.out)

    def test_firmware_tamper_rejected(self):
        record=self.session()
        path=self.out/'project/firmware-merged.bin'; path.write_bytes(path.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError,'File bytes changed'): check(record,self.out)

    def test_pin_and_net_mapping_mismatch_rejected(self):
        self.c['mappings'][0]['endpoint']='esp:5'
        with self.assertRaisesRegex(ValueError,'Mapped simulator pin'): inspect(self.c,self.stage,True)
        self.c=deepcopy(self.candidate);self.c['mappings'][0]['eda_net']='OUT_2'
        with self.assertRaisesRegex(ValueError,'JLCEDA netlist'): inspect(self.c,self.stage,True)

    def test_stale_uart_facts_rejected(self):
        self.c['auxiliary_mappings'][0]['endpoint']='esp:RX'
        with self.assertRaisesRegex(ValueError,'Auxiliary JLCEDA'): inspect(self.c,self.stage,True)

    def test_disconnected_diagram_even_with_updated_hash_rejected(self):
        row=next(r for r in self.c['files'] if r['role']=='diagram')
        diagram=json.loads(Path(row['path']).read_text(encoding='utf-8'))
        diagram['connections']=[c for c in diagram['connections'] if 'fixture:CH1' not in c[:2]]
        replacement=Path(self.local.name)/'diagram.json';replacement.write_text(json.dumps(diagram),encoding='utf-8')
        row.update(path=str(replacement),sha256=hashlib.sha256(replacement.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'disconnected'): inspect(self.c,self.stage,True)

    def test_config_cannot_load_unbound_firmware_or_custom_binary(self):
        row=next(r for r in self.c['files'] if r['role']=='wokwi_config')
        text=Path(row['path']).read_text(encoding='utf-8')
        for old,new in [('firmware-merged.bin','untracked.bin'),('uart-fixture.chip.wasm','untracked.wasm')]:
            replacement=Path(self.local.name)/('config-'+new+'.toml')
            replacement.write_text(text.replace(old,new),encoding='utf-8')
            row.update(path=str(replacement),sha256=hashlib.sha256(replacement.read_bytes()).hexdigest())
            with self.assertRaises(ValueError): inspect(self.c,self.stage,True)

    def test_complete_component_coverage_required(self):
        self.c['coverage'].pop()
        with self.assertRaisesRegex(ValueError,'Every JLCEDA native component'): inspect(self.c,self.stage,True)
        self.c=deepcopy(self.candidate);self.c['coverage'].pop(0)
        with self.assertRaisesRegex(ValueError,'Every design component'): inspect(self.c,self.stage,True)

    def test_agent_cannot_be_imported_as_user_feedback(self):
        record=self.session()
        observation=self.observation(record,'user','agent_execution')
        with self.assertRaisesRegex(ValueError,'cannot stand in'):
            observe(record,self.out,observation,Path(self.local.name),Path(self.local.name)/'bad')
        self.assertEqual(check(record,self.out)['user'],'pending')

    def test_agent_run_never_accepts_user(self):
        record=self.session(); observation=self.observation(record)
        result=observe(record,self.out,observation,Path(self.local.name),Path(self.local.name)/'run')
        self.assertEqual(result['agent'],'passed');self.assertEqual(result['user'],'pending')
        self.assertFalse(result['ready_for_pcb_finalization_from_simulation_records'])
        self.assertEqual(record['observations'],[])

    def test_observation_snapshot_copies_only_bound_files(self):
        record=self.session()
        (self.out/'untracked-note.txt').write_text('local unrelated note',encoding='utf-8')
        result=Path(self.local.name)/'observed'
        observe(record,self.out,self.observation(record),Path(self.local.name),result)
        self.assertFalse((result/'untracked-note.txt').exists())
        self.assertTrue((result/'project/firmware-merged.bin').is_file())
        self.assertTrue((result/'evidence/0-0.txt').is_file())

    def test_revised_candidate_and_old_feedback_rejected(self):
        record=self.session();record['candidate']['revision']='changed'
        with self.assertRaisesRegex(ValueError,'Candidate changed'): check(record,self.out)
        record['candidate_sha256']=fingerprint(record['candidate'])
        observation=self.observation(record);observation['candidate_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'Stale feedback'):
            observe(record,self.out,observation,Path(self.local.name),Path(self.local.name)/'old')

    def test_agent_log_cannot_be_reused_as_user_proof(self):
        record=self.session();observation=self.observation(record)
        run=Path(self.local.name)/'run';observe(record,self.out,observation,Path(self.local.name),run)
        updated=json.loads((run/'session.json').read_text(encoding='utf-8'))
        user=self.observation(updated,'user');user['evidence']=observation['evidence']
        with self.assertRaisesRegex(ValueError,'Agent log reused'):
            observe(updated,run,user,Path(self.local.name),Path(self.local.name)/'copied')

    def test_uncovered_models_block_even_after_separate_recorded_feedback(self):
        record=self.session();run=Path(self.local.name)/'run'
        observe(record,self.out,self.observation(record),Path(self.local.name),run)
        updated=json.loads((run/'session.json').read_text(encoding='utf-8'))
        result=observe(updated,run,self.observation(updated,'user'),Path(self.local.name),Path(self.local.name)/'feedback')
        self.assertEqual(result['user'],'accepted');self.assertEqual(result['agent'],'passed')
        self.assertFalse(result['ready_for_pcb_finalization_from_simulation_records'])
        self.assertEqual(result['physical_board'],'not_evaluated')

    def test_complete_synthetic_records_still_do_not_approve_factory_or_board(self):
        # Software branch fixture only, not an engineering claim about these parts.
        for row in self.c['coverage']:
            row.update(kind='behavioral_substitute',parts=['esp'],limitations='SYNTHETIC SOFTWARE RECORD TEST ONLY')
        record=self.session();run=Path(self.local.name)/'run'
        observe(record,self.out,self.observation(record),Path(self.local.name),run)
        updated=json.loads((run/'session.json').read_text(encoding='utf-8'))
        result=observe(updated,run,self.observation(updated,'user'),Path(self.local.name),Path(self.local.name)/'feedback')
        self.assertFalse(result['ready_for_pcb_finalization_from_simulation_records'])
        self.assertEqual(result['acceptance_target'],'firmware_interface_only')
        self.assertFalse(result['target_pcb_checks_bound'])
        self.assertEqual(result['factory_approval'],'not_evaluated')
        self.assertEqual(result['physical_board'],'not_evaluated')

    def test_hardware_only_can_be_not_applicable_without_new_firmware(self):
        self.c.update(applicability='not_applicable',reason='Hardware-only static reference; no runnable firmware supplied',
                      target=None,mappings=[],auxiliary_mappings=[],coverage=[],models=[],scenarios=[])
        self.c['files']=[r for r in self.c['files'] if r['role']=='design']
        record=self.session();result=check(record,self.out)
        self.assertEqual(result['applicability'],'not_applicable');self.assertEqual(result['user'],'pending')
        self.assertFalse(result['ready_for_pcb_finalization_from_simulation_records'])

    def test_snapshot_paths_cannot_escape(self):
        record=self.session();record['candidate']['files'][0]['path']='../outside.json'
        with self.assertRaises(ValueError): check(record,self.out)

    def test_model_binary_must_be_actual_wasm(self):
        row=next(r for r in self.c['files'] if r['id']=='model_binary')
        path=Path(self.local.name)/'fake.wasm';path.write_bytes(b'not a WASM module')
        row.update(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'compiled WASM'): inspect(self.c,self.stage,True)

    def test_actual_wasm_independent_protocol_harness(self):
        result=subprocess.run(['node',str(CASE/'test-model.cjs')],capture_output=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['positive_vectors'],8)


if __name__=='__main__': unittest.main()
