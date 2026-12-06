"""Synthetic manufacturing records exercise byte/version gates, not supplier approval."""
import copy
import contextlib
import csv
import hashlib
import json
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from codesign_agent import production as p
from codesign_agent.__main__ import main


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.source=self.root/'input';self.source.mkdir()
        (self.source/'fab.zip').write_bytes(b'SYNTHETIC TEST FIXTURE - no real manufacturing geometry')
        (self.source/'drawing.txt').write_text('SYNTHETIC TEST FIXTURE - drawing')
        self.table('bom.csv',['Comment','Designator','Footprint','嘉立创元件编号'],[['TEST-MCU','U1','QFN','C100'],['TEST-HEADER','J2','TH','C200']])
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','12','13','Top','0']])
        self.table('tht.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['J2','22','23','Top','0']])
        self.candidate={'candidate_version':'0.1','purpose':'test_fixture','project_id':'fixture_board','revision':'r1','stage':'production_candidate',
            'scope':{'assembly':True,'panel':True,'programming':False},'coordinate_frame':{'unit':'mm','view':'top','translation_mm':[2,3]},
            'part_locks':[{'designator':'J2','model':'TEST-HEADER','code':'C200'}],
            'files':[{'id':key,'role':role,'name':name,'path':name,'sha256':p.sha(self.source/name)}for key,role,name in [('cam','fabrication','fab.zip'),('bom','bom','bom.csv'),('smd','cpl_smd','smd.csv'),('tht','cpl_tht','tht.csv'),('drawing','panel_drawing','drawing.txt')]],
            'issues':[{'id':'hole_fit','question':'Confirm this fixture hole/pin fit.','required_origin':'factory'}]}
        self.prepared=self.root/'prepared';p.prepare(self.candidate,self.source,self.prepared)
        self.review=p.read_json(self.prepared/'review.json')

    def tearDown(self):self.tmp.cleanup()

    def table(self,name,fields,rows):
        with(self.source/name).open('w',encoding='utf-8',newline='')as f:
            w=csv.writer(f);w.writerow(fields);w.writerows(rows)

    def complete(self,review=None,base=None):
        review=copy.deepcopy(review or self.review);base=base or self.prepared
        raw=base/'fixture-reply.txt';raw.write_text('SYNTHETIC TEST FIXTURE ONLY - not a factory reply',encoding='utf-8')
        review['evidence']=[{'id':'fixture_reply','kind':'test_fixture','path':raw.name,'sha256':p.sha(raw),'source':'unit-test generator; no supplier','excerpt':'synthetic acceptance solely for software branch coverage'}]
        for row in review['checks']:
            row.update(status='accepted',evidence_ids=['fixture_reply'],reviewed_by='unit-test fixture',reviewed_at='2026-12-06T12:00:00+00:00',note='synthetic branch test, not engineering approval')
        return review

    def refresh(self):
        for row in self.candidate['files']:row['sha256']=p.sha(self.source/row['path'])

    def test_prepare_copies_inputs_and_stays_pending(self):
        report=p.check(self.review,self.prepared)
        self.assertEqual(report['status'],'blocked');self.assertEqual(report['parts'],2)
        self.assertEqual(report['candidate_sha256'],p.candidate_hash(self.candidate))
        self.assertFalse(report['external_actions_performed']);self.assertFalse(report['factory_authenticity_verified'])
        self.assertEqual({r['id']for r in report['blockers']},{r['id']for r in self.review['checks']})

    def test_fixture_complete_is_never_actual_production_release(self):
        report=p.check(self.complete(),self.prepared)
        self.assertEqual(report['status'],'test_fixture_records_complete');self.assertFalse(report['release_eligible_from_records'])

    def test_actual_record_branch_does_not_claim_supplier_authentication(self):
        # Exercise the actual-declaration branch in an isolated synthetic test.
        # These files are not a real supplier reply and are never published.
        review=self.complete();review['candidate']['purpose']='actual';review['candidate_sha256']=p.candidate_hash(review['candidate'])
        first=review['evidence'][0];first['kind']='factory';first['source']='synthetic unit-test factory declaration'
        second=copy.deepcopy(first);second.update(id='local_decl',kind='local',source='synthetic unit-test local declaration');review['evidence'].append(second)
        for row in review['checks']:row.update(candidate_sha256=review['candidate_sha256'],evidence_ids=[first['id'],second['id']])
        target=self.root/'actual-branch-test';report=p.freeze(review,self.prepared,target)
        self.assertEqual(report['snapshot'],'production-snapshot.zip');self.assertFalse(report['factory_authenticity_verified'])
        self.assertEqual(p.read_json(target/'release-manifest.json')['status'],'reviewed_file_snapshot')

    def test_explicit_programming_scope_adds_image_and_dual_review(self):
        self.candidate['scope']['programming']=True
        image=self.source/'image.bin';image.write_bytes(b'SYNTHETIC IMAGE')
        self.candidate['files'].append(dict(id='firmware',role='firmware_image',name=image.name,path=image.name,sha256=p.sha(image)))
        target=self.root/'programming';p.prepare(self.candidate,self.source,target)
        review=p.read_json(target/'review.json');self.assertIn('programming',{row['id']for row in review['checks']})
        self.assertTrue(p.check(self.complete(review,target),target)['recorded_checks_complete'])

    def test_snapshot_survives_relocation_and_hashes_match(self):
        out=self.root/'freeze';report=p.freeze(self.complete(),self.prepared,out)
        self.assertEqual(report['snapshot'],'test-fixture-snapshot.zip')
        record=p.read_json(out/'review-record.json');self.assertTrue(p.check(record,out)['recorded_checks_complete'])
        manifest=p.read_json(out/'release-manifest.json');self.assertEqual(manifest['review_record_sha256'],p.sha(out/'review-record.json'))
        with zipfile.ZipFile(out/report['snapshot'])as z:
            self.assertIn('NOT FOR PRODUCTION',z.read('READ_FIRST.txt').decode())
            for name,digest in manifest['files_sha256'].items():self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest)

    def test_pending_freeze_produces_report_without_manufacturing_zip(self):
        out=self.root/'pending';report=p.freeze(self.review,self.prepared,out)
        self.assertEqual(report['status'],'blocked');self.assertFalse(list(out.glob('*.zip')))

    def test_engineering_stage_remains_blocked_despite_complete_records(self):
        review=self.complete();review['candidate']['stage']='engineering_review';review['candidate_sha256']=p.candidate_hash(review['candidate'])
        for row in review['checks']:row['candidate_sha256']=review['candidate_sha256']
        self.assertIn('candidate_stage',{r['id']for r in p.check(review,self.prepared)['blockers']})

    def test_actual_candidate_cannot_use_fixture_evidence(self):
        review=self.complete();review['candidate']['purpose']='actual';review['candidate_sha256']=p.candidate_hash(review['candidate'])
        with self.assertRaisesRegex(ValueError,'Fixture evidence'):p.check(review,self.prepared)

    def test_accepted_without_factory_evidence_does_not_pass(self):
        review=self.complete();review['candidate']['purpose']='actual';review['candidate_sha256']=p.candidate_hash(review['candidate'])
        review['evidence'][0]['kind']='local'
        for row in review['checks']:row['candidate_sha256']=review['candidate_sha256']
        report=p.check(review,self.prepared)
        self.assertIn('factory_dfm',{r['id']for r in report['blockers']});self.assertIn('local_verification',report['accepted_checks'])

    def test_candidate_bytes_and_evidence_bytes_are_rechecked(self):
        review=self.complete();file=self.prepared/review['candidate']['files'][0]['path'];before=file.read_bytes();file.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'File bytes changed'):p.check(review,self.prepared)
        file.write_bytes(before);(self.prepared/'fixture-reply.txt').write_text('changed reply')
        with self.assertRaisesRegex(ValueError,'Evidence bytes changed'):p.check(review,self.prepared)

    def test_stale_acceptance_digest_is_blocked(self):
        review=self.complete();review['checks'][0]['candidate_sha256']='0'*64
        self.assertTrue(any('another candidate' in row['reason']for row in p.check(review,self.prepared)['blockers']))

    def test_rejected_missing_or_weakened_checks_do_not_pass(self):
        review=self.complete();review['checks'][0]['status']='changes_requested';self.assertEqual(p.check(review,self.prepared)['status'],'blocked')
        review=self.complete();review['checks'].pop()
        with self.assertRaisesRegex(ValueError,'checks missing'):p.check(review,self.prepared)
        review=self.complete();review['checks'][0]['question']='skip checking'
        with self.assertRaisesRegex(ValueError,'question changed'):p.check(review,self.prepared)

    def test_review_must_name_reviewer_and_timezone(self):
        for field,value in [('reviewed_by',''),('reviewed_at','2026-12-06T12:00:00')]:
            review=self.complete();review['checks'][0][field]=value
            self.assertEqual(p.check(review,self.prepared)['status'],'blocked')

    def test_duplicate_reference_missing_tht_and_units_rejected(self):
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','12','13','Top','0'],['U1','12','13','Top','0']]);self.refresh()
        with self.assertRaisesRegex(ValueError,'duplicate CPL'):p.inspect_candidate(self.candidate,self.source,True)
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','12mm','13','Top','0']]);self.refresh()
        with self.assertRaisesRegex(ValueError,'numeric'):p.inspect_candidate(self.candidate,self.source,True)
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','12','13','Top','0']]);self.refresh();self.candidate['files']=[r for r in self.candidate['files']if r['role']!='cpl_tht']
        with self.assertRaisesRegex(ValueError,'sets differ'):p.inspect_candidate(self.candidate,self.source,True)

    def next_revision(self):
        self.candidate['revision']='r2';target=self.root/'r2';p.prepare(self.candidate,self.source,target,self.prepared/'review.json')
        return target,p.read_json(target/'review.json')

    def test_frame_only_change_is_recognized_without_inheriting_approvals(self):
        self.candidate['coordinate_frame']['translation_mm']=[12,23]
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','22','33','Top','0']])
        self.table('tht.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['J2','32','43','Top','0']]);self.refresh()
        target,review=self.next_revision();diff=p.check(review,target)['change_comparison']
        self.assertTrue(diff['declared_frame_changed']);self.assertFalse(diff['semantic_bom_cpl_changed'])
        self.assertTrue(all(r['status']=='open'for r in review['checks']));self.assertFalse(diff['prior_approvals_reusable'])

    def test_double_translation_is_exposed_and_requires_change_review(self):
        self.candidate['coordinate_frame']['translation_mm']=[12,23]
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','32','53','Top','0']])
        self.table('tht.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['J2','42','63','Top','0']]);self.refresh()
        target,review=self.next_revision();report=p.check(review,target)
        self.assertEqual(report['change_comparison']['unexplained_uniform_shift_mm'],['10','20'])
        self.assertIn('design_change_review',{r['id']for r in report['blockers']})

    def test_bom_substitution_and_rotation_change_are_reported(self):
        self.table('bom.csv',['Comment','Designator','Footprint','嘉立创元件编号'],[['TEST-OTHER','U1','QFN','C101'],['TEST-HEADER','J2','TH','C200']])
        self.table('smd.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],[['U1','12','13','Top','180']]);self.refresh()
        target,review=self.next_revision();diff=p.check(review,target)['change_comparison']
        self.assertEqual([r['designator']for r in diff['bom']],['U1']);self.assertEqual([r['designator']for r in diff['placements']],['U1'])

    def test_baseline_lock_and_issue_cannot_be_dropped(self):
        self.candidate['part_locks']=[]
        with self.assertRaisesRegex(ValueError,'lock removed'):self.next_revision()
        self.candidate['part_locks']=copy.deepcopy(self.review['candidate']['part_locks']);self.candidate['issues']=[]
        target,review=self.next_revision();self.assertEqual(review['candidate']['issues'],self.review['candidate']['issues'])

    def test_changed_scope_and_missing_firmware_are_rejected(self):
        self.candidate['scope']['programming']=True
        with self.assertRaisesRegex(ValueError,'scope-required'):p.inspect_candidate(self.candidate,self.source,True)
        self.candidate['scope']['programming']=False;self.candidate['scope']['panel']=False
        with self.assertRaisesRegex(ValueError,'scope changed'):self.next_revision()

    def test_bare_pcb_scope_does_not_require_firmware_bom_or_assembly(self):
        self.candidate['scope']={'assembly':False,'panel':False,'programming':False}
        self.candidate['files']=self.candidate['files'][:1];self.candidate['part_locks']=[];self.candidate['issues']=[]
        out=self.root/'bare';p.prepare(self.candidate,self.source,out);review=p.read_json(out/'review.json')
        self.assertEqual({r['id']for r in review['checks']},{'local_verification','factory_dfm','final_production_review'})
        self.assertTrue(p.check(self.complete(review,out),out)['recorded_checks_complete'])

    def test_baseline_and_evidence_survive_snapshot_relocation(self):
        target,review=self.next_revision();out=self.root/'r2-frozen';p.freeze(self.complete(review,target),target,out)
        moved=self.root/'moved';out.rename(moved)
        self.assertTrue(p.check(p.read_json(moved/'review-record.json'),moved)['recorded_checks_complete'])

    def test_case_colliding_file_ids_rejected_before_copy(self):
        self.candidate['files'][1]['id']='CAM'
        with self.assertRaisesRegex(ValueError,'case-colliding'):p.inspect_candidate(self.candidate,self.source,True)

    def test_paths_overwrite_nonfinite_and_duplicate_json_are_rejected(self):
        with self.assertRaisesRegex(ValueError,'overwrite'):p.prepare(self.candidate,self.source,self.prepared)
        review=copy.deepcopy(self.review);review['candidate']['files'][0]['path']='../input/fab.zip'
        with self.assertRaisesRegex(ValueError,'escapes'):p.check(review,self.prepared)
        file=self.root/'bad.json';file.write_text('{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError,'Duplicate JSON'):p.read_json(file)
        file.write_text('{"x":NaN}')
        with self.assertRaisesRegex(ValueError,'Non-finite'):p.read_json(file)

    def test_cli_prepare_check_freeze_exit_states(self):
        spec=self.source/'candidate.json';p.write_json(spec,self.candidate)
        out=self.root/'cli'
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(['production','prepare',str(spec),'--output',str(out)]),0)
            self.assertEqual(main(['production','check',str(out/'review.json'),'--output',str(self.root/'cli-check')]),1)
            self.assertEqual(main(['production','freeze',str(out/'review.json'),'--output',str(self.root/'cli-freeze')]),1)
            self.assertEqual(main(['production','check',str(out/'review.json'),'--output',str(self.root/'cli-check')]),2)


if __name__=='__main__':unittest.main()
