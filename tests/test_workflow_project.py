"""Workflow semantics and local HTTP boundary, not copies of UI wording."""
from copy import deepcopy
import hashlib
from http.client import HTTPConnection
import importlib.util
import json
from pathlib import Path
import re
import shutil
import tempfile
import threading
import unittest

from codesign_agent.workflow import Store, preview, configuration
from codesign_agent.workflow_web import server

ROOT=Path(__file__).resolve().parents[1]


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/'project'
        shutil.copytree(ROOT/'examples/workflow-project/ready',self.root)
        self.store=Store(self.root);self.state=self.store.load()

    def tearDown(self):self.temp.cleanup()

    def change(self,areas,stage='circuit',config=None):
        return dict(base_revision=1,stage=stage,areas=areas,note='Realistic change request; no EDA run is implied.',configuration=config)

    def test_three_forms_and_independent_firmware_options(self):
        for form in ('development_board','module','chip'):
            for generate,reference,mod in [(False,False,'not_applicable'),(False,True,'forbidden'),(True,False,'not_applicable'),(True,True,'allowed')]:
                d=deepcopy(self.state['delivery']);d['form']=form
                configuration(d,dict(generate=generate,reference=reference,modification=mod,runnable=reference))

    def test_mechanical_change_preserves_firmware_but_invalidates_target_pcb_tests(self):
        original=(self.root/'revisions/000001.json').read_bytes()
        changed=self.store.change(self.change(['mechanical'],stage='requirements'))
        statuses={r['id']:r['status'] for r in changed['stages']}
        self.assertEqual(statuses['firmware'],'completed');self.assertEqual(statuses['user_test'],'stale')
        self.assertEqual(statuses['agent_test'],'stale')
        self.assertEqual(next(s for s in self.store.load(1)['stages'] if s['id']=='user_test')['status'],'awaiting_user')
        self.assertEqual(statuses['pcb'],'stale');self.assertEqual(statuses['manufacturing'],'stale')
        self.assertEqual(original,(self.root/'revisions/000001.json').read_bytes())
        self.assertEqual(self.store.load(1)['revision'],1)

    def test_pin_change_invalidates_electrical_and_firmware_evidence(self):
        result=self.store.change(self.change(['pins']))
        for s in result['stages']:
            if s['id'] in ('circuit','firmware','agent_test','user_test','pcb'):
                self.assertEqual(s['status'],'stale')
                self.assertTrue(s['evidence'])
        self.assertEqual(result['event']['execution'],'pending_host_execution')

    def test_description_edit_does_not_invalidate_technical_results(self):
        state=self.store.change(self.change(['documentation']))
        self.assertEqual([s['status'] for s in state['stages']],[s['status'] for s in self.state['stages']])

    def test_concurrent_stale_revision_cannot_overwrite(self):
        self.store.change(self.change(['documentation']))
        with self.assertRaisesRegex(ValueError,'Revision conflict'):self.store.change(self.change(['pins']))
        self.assertFalse((self.root/'revisions/000003.json').exists())

    def test_direct_board_skips_pcb_but_keeps_real_test_and_existing_firmware(self):
        d=deepcopy(self.state['delivery']);d.update(form='development_board',custom_pcb=False)
        f=dict(generate=False,reference=True,modification='forbidden',runnable=True)
        result=self.store.change(self.change(['requirements'],'solution',dict(delivery=d,firmware=f)))
        statuses={s['id']:s['status'] for s in result['stages']}
        self.assertEqual(statuses['pcb'],'not_applicable');self.assertEqual(statuses['manufacturing'],'not_applicable')
        self.assertEqual(statuses['firmware'],'not_applicable');self.assertNotEqual(statuses['physical'],'not_applicable')
        self.assertNotEqual(statuses['user_test'],'not_applicable')

    def test_no_runnable_firmware_is_explicit_not_applicable(self):
        f=deepcopy(self.state['firmware']);f.update(generate=False,reference=False,modification='not_applicable',runnable=False)
        result=self.store.change(self.change(['firmware'],'solution',dict(delivery=self.state['delivery'],firmware=f)))
        self.assertEqual(next(s for s in result['stages'] if s['id']=='user_test')['status'],'not_applicable')

    def test_locked_purchased_board_identity_cannot_silently_change(self):
        d=deepcopy(self.state['delivery']);d['purchased'][0]['model']='Different connector'
        with self.assertRaisesRegex(ValueError,'Locked purchased'):self.store.change(self.change(['requirements'],'solution',dict(delivery=d,firmware=self.state['firmware'])))

    def test_chip_cannot_skip_custom_pcb(self):
        d=deepcopy(self.state['delivery']);d.update(form='chip',custom_pcb=False)
        with self.assertRaisesRegex(ValueError,'require a custom'):configuration(d,self.state['firmware'])

    def test_tampered_evidence_or_head_rejected(self):
        proof=self.state['stages'][0]['evidence'][0]
        (self.root/proof['path']).write_text('changed',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'evidence changed'):self.store.load()

    def observation(self,stage,kind):
        proof=deepcopy(next(s for s in self.state['stages'] if s['id']=='agent_test')['evidence'][0])
        proof['path']=str(self.root/proof['path']);proof['kind']=kind
        return dict(base_revision=1,stage=stage,status='completed',note='Imported actual host evidence; source remains the host responsibility.',blockers=[],evidence=[proof])

    def test_agent_result_cannot_accept_user_or_factory_or_physical(self):
        for stage in ['user_test','manufacturing','physical']:
            with self.assertRaisesRegex(ValueError,'cannot replace'):self.store.record(self.observation(stage,'agent_execution'),self.root)
        self.assertEqual(self.store.load()['revision'],1)

    def test_imported_user_feedback_requires_upstream_validity(self):
        self.store.change(self.change(['pins']))
        observation=self.observation('user_test','user_feedback');observation['base_revision']=2
        with self.assertRaisesRegex(ValueError,'upstream'):self.store.record(observation,self.root)

    def test_host_new_firmware_invalidates_downstream_and_preserves_prior(self):
        self.store.record(self.observation('firmware','tool_execution'),self.root)
        result=self.store.load();statuses={s['id']:s['status'] for s in result['stages']}
        self.assertEqual(statuses['agent_test'],'stale');self.assertEqual(statuses['user_test'],'stale')
        self.assertEqual(statuses['pcb'],'completed')

    def test_parent_completed_cannot_hide_open_delivery_gates(self):
        with self.assertRaises(ValueError):self.store.record(self.observation('delivery','design_record'),self.root)


class WorkflowHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/'project'
        shutil.copytree(ROOT/'examples/workflow-project/ready',self.root)
        self.httpd=server(self.root,0);self.port=self.httpd.server_port
        self.thread=threading.Thread(target=self.httpd.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.httpd.shutdown();self.httpd.server_close();self.thread.join();self.temp.cleanup()
    def request(self,path,body=None,headers=None):
        c=HTTPConnection('127.0.0.1',self.port,timeout=5)
        c.request('POST' if body is not None else 'GET',path,body,headers or {})
        r=c.getresponse();result=(r.status,r.read(),dict(r.getheaders()));c.close();return result
    def test_local_page_assets_and_snapshot(self):
        status,body,headers=self.request('/')
        self.assertEqual(status,200);self.assertIn(b'studio.js',body)
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        for path in ['/workflow.js','/workflow.css','/records','/api/state','/api/studio','/studio.js','/studio.css','/studio-licenses.txt']:
            self.assertEqual(self.request(path)[0],200)
        status,body,_=self.request('/artifact/1/agent_test/0')
        self.assertEqual(status,200);self.assertIn(b'FIXTURE COMPLETE',body)
    def test_cross_origin_host_and_missing_token_rejected(self):
        self.assertEqual(self.request('/api/state',headers={'Host':'evil.example'})[0],403)
        self.assertEqual(self.request('/api/change',b'{}')[0],403)
        self.assertEqual(Store(self.root).load()['revision'],1)
    def test_discussion_round_trip_does_not_change_revision(self):
        _, page, _ = self.request('/')
        token = re.search(rb'name="workflow-token" content="([^"]+)"', page).group(1).decode()
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'X-Workflow-Token': token,
                   'Content-Type': 'application/json'}
        message = dict(revision=1, topic='flow:pcb', text='板宽是多少？', after=0, reply_to=None)
        status, body, _ = self.request('/api/discussion', json.dumps(message), headers)
        self.assertEqual(status, 200)
        saved = json.loads(body)
        self.assertEqual(saved[0]['text'], message['text'])
        self.assertEqual(saved[0]['role'], 'user')
        self.assertEqual(self.request('/api/discussion', json.dumps(message), headers)[0], 409)
        self.assertEqual(json.loads(self.request('/api/discussion?revision=1')[1]), saved)
        self.assertEqual(Store(self.root).load()['revision'], 1)
    def test_save_preview_and_version_conflict(self):
        _,body,_=self.request('/');token=re.search(rb'name="workflow-token" content="([^"]+)"',body).group(1).decode()
        headers={'Origin':f'http://127.0.0.1:{self.port}','X-Workflow-Token':token,'Content-Type':'application/json'}
        data=dict(base_revision=1,stage='circuit',areas=['pins'],note='Change interface mapping',configuration=None)
        self.assertEqual(self.request('/api/preview',json.dumps(data),headers)[0],200)
        self.assertEqual(Store(self.root).load()['revision'],1)
        self.assertEqual(self.request('/api/change',json.dumps(data),headers)[0],200)
        self.assertEqual(self.request('/api/change',json.dumps(data),headers)[0],409)
        self.assertEqual(self.request('/artifact/1/circuit/0')[0],200)
    def test_traversal_and_imported_active_content_not_executable(self):
        self.assertEqual(self.request('/artifact/1/../../HEAD.json')[0],400)
        self.assertEqual(self.request('/HEAD.json')[0],404)


if __name__=='__main__':unittest.main()
