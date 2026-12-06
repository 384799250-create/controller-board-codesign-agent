from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from codesign_agent.selection import prepare_handoff, select_modules, selection_markdown


ROOT=Path(__file__).resolve().parents[1]
DAY=date(2026,12,6)


def request(name='s3_memory'):
    return json.loads((ROOT/'examples/selection'/(name+'.json')).read_text(encoding='utf-8'))


def select(name='s3_memory', **kwargs):
    return select_modules(request(name),today=DAY,**kwargs)


class RecommendationTests(unittest.TestCase):
    def test_capacity_growth_is_explained_as_a_real_alternative(self):
        report=select()
        self.assertEqual(report['report_version'],'0.2')
        self.assertEqual(report['primary_recommendation'],'ESP32-S3-WROOM-1-N8R8')
        self.assertEqual(report['alternatives'],['ESP32-S3-WROOM-1-N16R8'])
        backup=report['recommendations'][1]
        self.assertTrue(any('Flash 比主推荐多 8192KiB' in x for x in backup['advantages']))
        self.assertTrue(any('没有当前有效采购报价' in x for x in backup['tradeoffs']))
        self.assertTrue(backup['next_steps'])

    def test_untested_parts_can_be_recommended_and_selected(self):
        data=request();data['requirements']['min_flash_kib']['value']=4096
        report=select_modules(data,today=DAY,chosen_model='ESP32-S3-WROOM-1-N4R8')
        self.assertEqual(report['status'],'selected')
        self.assertEqual(report['selected']['model'],'ESP32-S3-WROOM-1-N4R8')
        selected=next(x for x in report['recommendations'] if x['model']==report['selected']['model'])
        self.assertEqual(selected['verification']['historical_cases'],[])
        self.assertTrue(all(x=='not_run' for x in selected['verification']['this_project'].values()))
        template=json.loads((ROOT/'examples/hardware/s3_gpio_breakout.json').read_text(encoding='utf-8'))
        next(f for f in template['facts'] if f['id']=='module_model')['value']='ESP32-S3-WROOM-1-N4R8'
        handoff,spec=prepare_handoff(template,report)
        self.assertEqual(handoff['status'],'ready')
        self.assertIsNotNone(spec)
        self.assertEqual(selected['verification']['generation_support'],'runtime_match')

    def test_historical_evidence_is_scoped_and_never_marks_current_project_passed(self):
        report=select()
        p=report['recommendations'][0]
        history=p['verification']['historical_cases'][0]
        self.assertEqual(history['status'],'schematic_verified')
        self.assertIn('GPIO4/5',history['scope'])
        self.assertEqual(history['checks']['schematic_drc'],'passed')
        self.assertEqual(history['format_summary']['warning'],1)
        self.assertTrue(all(s=='not_run' for s in p['verification']['this_project'].values()))
        self.assertEqual(report['checks']['eda'],'not_run')

    def test_missing_or_mismatched_history_does_not_gate_datasheet_recommendation(self):
        with tempfile.TemporaryDirectory() as temp:
            registry=Path(temp)/'cases.json'
            with patch('codesign_agent.recommendations.VERIFICATION_CASES',registry):
                self.assertEqual(select()['status'],'recommended')
            original=json.loads((ROOT/'codesign_agent/catalog/verification-cases.json').read_text(encoding='utf-8'))
            original['cases'][0]['sha256']='0'*64
            registry.write_text(json.dumps(original),encoding='utf-8')
            with patch('codesign_agent.recommendations.VERIFICATION_CASES',registry):
                report=select()
                self.assertEqual(report['status'],'recommended')
                self.assertEqual(report['recommendations'][0]['verification']['historical_cases'][0]['status'],'hash_mismatch')

    def test_existing_recipe_never_biases_primary_and_backups_all_satisfy_constraints(self):
        report=select('wifi_small')
        self.assertEqual(report['primary_recommendation'],'ESP32-C3-WROOM-02-N4')
        self.assertIn('ESP32-S3-WROOM-1-N8R8',report['alternatives'])
        self.assertLessEqual(len(report['recommendations']),4)
        for name in ['wifi_small','s3_memory','gpio35','classic_bluetooth','quoted_choice','antenna_choice']:
            r=select(name);eligible={p['model'] for p in r['candidates'] if p['status']=='eligible'}
            self.assertTrue({p['model'] for p in r['recommendations']} <= eligible)
        self.assertNotIn('ESP32-S3-WROOM-1-N8R8',[p['model'] for p in select('gpio35')['recommendations']])

    def test_tie_has_no_arbitrary_primary_and_explicit_choice_resolves_question(self):
        report=select('antenna_choice')
        self.assertIsNone(report['primary_recommendation'])
        self.assertEqual(report['status'],'needs_choice')
        self.assertEqual(len(report['objective_finalists']),2)
        report=select('antenna_choice',chosen_model='ESP32-C3-WROOM-02U-N4')
        self.assertEqual(report['status'],'selected')
        self.assertEqual(report['questions'],[])
        self.assertIsNone(report['primary_recommendation'])
        self.assertIn('已明确选择',selection_markdown(report))

    def test_user_can_choose_feasible_part_beyond_shortlist_but_cannot_override_hard_constraints(self):
        report=select('wifi_small',chosen_model='ESP32-S3-WROOM-1-N16R8')
        self.assertEqual(report['selected']['model'],'ESP32-S3-WROOM-1-N16R8')
        self.assertIn('ESP32-S3-WROOM-1-N16R8',[p['model'] for p in report['recommendations']])
        self.assertLessEqual(len(report['recommendations']),4)
        for model in ['ESP32-S3-WROOM-1-N8','ESP32-S3-WROOM-1-N8R16','STM32F411CEU6']:
            with self.subTest(model=model),self.assertRaisesRegex(ValueError,'CHOICE_NOT_ELIGIBLE'):
                select(chosen_model=model)
        data=request();data['requirements']['requested_model']['value']='ESP32-S3-WROOM-1-N8R8'
        with self.assertRaisesRegex(ValueError,'CHOICE_NOT_ELIGIBLE'):
            select_modules(data,today=DAY,chosen_model='ESP32-S3-WROOM-1-N16R8')

    def test_price_comparison_is_backed_by_quotes_and_pending_evidence_has_no_primary(self):
        report=select('quoted_choice')
        self.assertEqual(report['primary_recommendation'],'ESP32-S3-WROOM-1-N4')
        backup=next(p for p in report['recommendations'] if p['model']=='ESP32-C3-WROOM-02-N4')
        self.assertTrue(any('输入单价比主推荐高 5元' in x for x in backup['tradeoffs']))
        for name in ['missing_quote','unknown_memory','high_temp_r8']:
            r=select(name)
            self.assertIsNone(r['primary_recommendation'])
            self.assertEqual(r['recommendations'],[])


class ChoiceCliTests(unittest.TestCase):
    def run_cli(self,*args):
        return subprocess.run([sys.executable,'-m','codesign_agent',*map(str,args)],cwd=ROOT,capture_output=True)

    def test_choice_is_saved_with_readable_comparison_and_next_steps(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'out'
            done=self.run_cli('select',ROOT/'examples/selection/s3_memory.json','--choose-model','ESP32-S3-WROOM-1-N16R8','--output',out)
            self.assertEqual(done.returncode,0,done.stderr)
            report=json.loads((out/'selection-report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['selection_decision']['method'],'explicit_choice')
            text=(out/'selection-report.md').read_text(encoding='utf-8')
            for phrase in ['主推荐','已明确选择','优势与适用条件','取舍与待核实事项','选定后的验证计划','本项目的原理图、编译和实板检查均未执行']:
                self.assertIn(phrase,text)
            self.assertFalse((out/'selected-spec.json').exists())

    def test_plan_choice_requires_request_and_still_enforces_recipe_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'out'
            args=['plan',ROOT/'examples/hardware/s3_gpio_breakout.json','--choose-model','ESP32-S3-WROOM-1-N16R8','--output',out]
            self.assertEqual(self.run_cli(*args).returncode,2)
            self.assertFalse(out.exists())
            self.assertEqual(self.run_cli(*args,'--selection',ROOT/'examples/selection/s3_memory.json').returncode,2)
            self.assertFalse(out.exists())
            good=Path(temp)/'good'
            done=self.run_cli('plan',ROOT/'examples/hardware/s3_gpio_breakout.json','--choose-model','ESP32-S3-WROOM-1-N8R8','--selection',ROOT/'examples/selection/s3_memory.json','--output',good)
            self.assertEqual(done.returncode,0,done.stderr)
            report=json.loads((good/'plan.json').read_text(encoding='utf-8'))
            self.assertEqual(report['selection']['status'],'selected')


if __name__=='__main__':
    unittest.main()
