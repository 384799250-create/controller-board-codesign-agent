import copy
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from codesign_agent.eda_runner import generate
from codesign_agent.selection import CATALOG, check_selection_for_spec, prepare_handoff, select_modules


ROOT = Path(__file__).resolve().parents[1]
DAY = date(2026,12,6)


def example(name='s3_memory'):
    return json.loads((ROOT/'examples/selection'/(name+'.json')).read_text(encoding='utf-8'))


def design():
    return json.loads((ROOT/'examples/hardware/s3_gpio_breakout.json').read_text(encoding='utf-8'))


def choose(data):
    return select_modules(data,today=DAY)


class SelectionTests(unittest.TestCase):
    def test_catalog_ordering_strings_have_official_evidence(self):
        catalog=json.loads(CATALOG.read_text(encoding='utf-8'))
        self.assertEqual(len(catalog['variants']),34)
        self.assertEqual(len({p['model'] for p in catalog['variants']}),34)
        for part in catalog['variants']:
            text=(ROOT/'artifacts/selection/2026-12-06/sources'/(part['source']+'-excerpts.txt')).read_text(encoding='utf-8')
            self.assertIn(part['model'],text)
        self.assertTrue(all('STM32' not in p['model'] for p in catalog['variants']))

    def test_all_published_cases(self):
        expected=json.loads((ROOT/'examples/selection/expected.json').read_text(encoding='utf-8'))
        for name,(status,model) in expected['cases'].items():
            with self.subTest(name=name):
                report=choose(example(name))
                self.assertEqual(report['status'],status,report['findings'])
                self.assertEqual(report['selected']['model'] if report['selected'] else None,model)
                self.assertEqual(report['checks']['eda'],'not_run')

    def test_unknown_proposed_and_fabricated_evidence_block(self):
        for status in ['unknown','proposed']:
            data=example();f=data['requirements']['min_psram_kib']
            f.update(status=status,value=None if status=='unknown' else 8192,question='确认软件 PSRAM 预算。')
            report=choose(data)
            self.assertEqual(report['status'],'blocked')
            self.assertIsNone(report['selected'])
            self.assertTrue(report['questions'])
        data=example();data['sources'][0]['kind']='test_fixture'
        self.assertEqual(choose(data)['findings'][0]['code'],'FIXTURE_IN_DESIGN')

    def test_exact_model_does_not_fallback_even_if_a_better_supported_recipe_exists(self):
        data=example();data['requirements']['requested_model']['value']='ESP32-S3-WROOM-1-N8'
        report=choose(data)
        self.assertEqual(report['status'],'no_match')
        self.assertIsNone(report['selected'])
        data['requirements']['requested_model']['value']='STM32F411CEU6'
        report=choose(data)
        self.assertEqual(report['status'],'no_match')
        self.assertIn('UNSUPPORTED_MODEL',{f['code'] for f in report['findings']})

    def test_gpio_psram_input_only_and_straps_are_distinct(self):
        data=example('gpio35');report=choose(data)
        r8=next(c for c in report['candidates'] if c['model']=='ESP32-S3-WROOM-1-N8R8')
        self.assertIn('PSRAM_PIN',{r['code'] for r in r8['reasons']})
        data=example('classic_bluetooth')
        data['requirements']['gpios']['value']=[{'gpio':35,'direction':'output'}]
        report=choose(data)
        self.assertEqual(report['status'],'no_match')
        self.assertIn('INPUT_ONLY',{r['code'] for c in report['candidates'] for r in c['reasons']})
        data['requirements']['gpios']['value']=[{'gpio':35,'direction':'input'}]
        self.assertEqual(choose(data)['status'],'recommended')
        data['requirements']['gpios']['value']=[{'gpio':0,'direction':'output'}]
        self.assertEqual(choose(data)['status'],'no_match')

    def test_classic_r2_reserves_gpio16(self):
        data=example('classic_bluetooth');data['requirements']['min_psram_kib']['value']=2048
        data['requirements']['gpios']['value']=[{'gpio':16,'direction':'input'}]
        report=choose(data)
        self.assertEqual(report['status'],'no_match')
        self.assertIn('PSRAM_PIN',{r['code'] for c in report['candidates'] for r in c['reasons']})

    def test_usb_serial_is_not_usb_otg_and_fixed_pins_conflict(self):
        data=example('wifi_small');data['requirements']['families']['value']=['esp32-c3']
        data['requirements']['required_features']['value']=['usb_host']
        self.assertEqual(choose(data)['status'],'no_match')
        data['requirements']['required_features']['value']=['usb_serial_jtag']
        data['requirements']['gpios']['value']=[{'gpio':18,'direction':'output'}]
        self.assertEqual(choose(data)['status'],'no_match')

    def test_hard_temperature_supply_and_size_constraints(self):
        self.assertEqual(choose(example('high_temp_r8'))['status'],'no_match')
        data=example();data['requirements']['supply_v']['value']={'min':4.8,'max':5.2}
        self.assertEqual(choose(data)['status'],'no_match')
        data=example();data['requirements']['max_size_mm']['value']=[17,30,4]
        self.assertEqual(choose(data)['status'],'no_match')

    def test_equal_candidates_require_a_choice_instead_of_alphabetic_bias(self):
        report=choose(example('antenna_choice'))
        self.assertEqual(report['status'],'needs_choice')
        self.assertIsNone(report['selected'])
        self.assertEqual(len(report['objective_finalists']),2)
        self.assertIsNone(report['primary_recommendation'])

    def test_price_requires_complete_current_quantity_specific_quotes(self):
        report=choose(example('quoted_choice'))
        self.assertEqual(report['selected']['model'],'ESP32-S3-WROOM-1-N4')
        for change in ['expired','future','quantity','missing']:
            data=example('quoted_choice')
            quotes=data['requirements']['purchase']['value']['quotes']
            if change=='expired':quotes[0].update(as_of='2026-12-04',valid_until='2026-12-05')
            if change=='future':quotes[0].update(as_of='2026-12-07',valid_until='2026-12-08')
            if change=='quantity':quotes[0]['quantity']=100
            if change=='missing':quotes.pop(0)
            with self.subTest(change=change):
                report=choose(data)
                self.assertEqual(report['status'],'blocked')
                self.assertIsNone(report['selected'])
        data=example('wifi_small');data['requirements']['objective']['value']='lowest_quoted_price'
        self.assertEqual(choose(data)['status'],'blocked')

    def test_budget_and_stock_rejections_use_quote_not_memory(self):
        data=example('quoted_choice')
        data['requirements']['purchase']['value']['max_unit_cny']=10
        self.assertEqual(choose(data)['status'],'no_match')
        data=example('quoted_choice')
        for q in data['requirements']['purchase']['value']['quotes']:q['available_quantity']=0
        self.assertEqual(choose(data)['status'],'no_match')

    def test_malformed_values_produce_reports_without_crashes(self):
        for key in example()['requirements']:
            for value in [None,True,{},['bad'],10**400]:
                data=example();data['requirements'][key]['value']=value
                with self.subTest(key=key,value_type=type(value).__name__):
                    report=choose(data)
                    self.assertIn(report['status'],['invalid','recommended','needs_choice','blocked','no_match'])
        for key in ['project','sources','requirements']:
            data=example();data[key]='bad'
            self.assertEqual(choose(data)['status'],'invalid')

    def test_input_is_not_mutated(self):
        data=example();original=copy.deepcopy(data);choose(data)
        self.assertEqual(data,original)

    def test_handoff_checks_model_pin_direction_supply_and_generation_support(self):
        report=choose(example());template=design()
        status,copy_of_spec=prepare_handoff(template,report)
        self.assertEqual(status['status'],'ready')
        self.assertEqual(copy_of_spec,template)
        copy_of_spec['project']['title']='changed'
        self.assertNotEqual(copy_of_spec,template)
        status,data=prepare_handoff(template,choose(example('wifi_small')))
        self.assertEqual(status['status'],'blocked');self.assertIsNone(data)
        self.assertIn('GENERATION_NOT_ADAPTED',status['reason'])
        template=design();next(f for f in template['facts'] if f['id']=='module_model')['value']='ESP32-S3-WROOM-1-N8'
        self.assertIn('MODEL_LOCK_CONFLICT',prepare_handoff(template,report)[0]['reason'])
        request=example();request['requirements']['gpios']['value']=[{'gpio':6,'direction':'output'}]
        self.assertIn('GPIO_HANDOFF_CONFLICT',prepare_handoff(design(),choose(request))[0]['reason'])
        request=example();request['requirements']['supply_v']['value']={'min':3.25,'max':3.35}
        self.assertIn('SUPPLY_HANDOFF_CONFLICT',prepare_handoff(design(),choose(request))[0]['reason'])

    def test_bad_selection_cannot_start_editor(self):
        with tempfile.TemporaryDirectory() as temp,patch('codesign_agent.eda_runner.Client') as client:
            with self.assertRaisesRegex(ValueError,'SELECTION_GATE'):
                generate(design(),'unused',Path(temp)/'result',selection=choose(example('unknown_memory')))
            client.assert_not_called()
            self.assertFalse((Path(temp)/'result').exists())


class SelectionCliTests(unittest.TestCase):
    def run_cli(self,*args):
        return subprocess.run([sys.executable,'-m','codesign_agent',*map(str,args)],cwd=ROOT,capture_output=True)

    def test_select_and_plan_keep_real_selection_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)/'selected'
            done=self.run_cli('select',ROOT/'examples/selection/s3_memory.json','--design-spec',ROOT/'examples/hardware/s3_gpio_breakout.json','--output',output)
            self.assertEqual(done.returncode,0,done.stderr)
            self.assertTrue((output/'selected-spec.json').exists())
            self.assertIn('ESP32-S3-WROOM-1-N8R8',(output/'selection-report.md').read_text(encoding='utf-8'))
            plan=Path(temp)/'plan'
            done=self.run_cli('plan',output/'selected-spec.json','--selection',ROOT/'examples/selection/s3_memory.json','--output',plan)
            self.assertEqual(done.returncode,0,done.stderr)
            self.assertEqual(json.loads((plan/'plan.json').read_text(encoding='utf-8'))['selection']['selected']['model'],'ESP32-S3-WROOM-1-N8R8')

    def test_blocked_handoff_does_not_export_design_or_replace_existing_results(self):
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)/'out'
            args=('select',ROOT/'examples/selection/wifi_small.json','--design-spec',ROOT/'examples/hardware/s3_gpio_breakout.json','--output',output)
            self.assertEqual(self.run_cli(*args).returncode,1)
            self.assertTrue((output/'selection-report.json').exists())
            self.assertFalse((output/'selected-spec.json').exists())
            before=(output/'selection-report.json').read_bytes()
            self.assertEqual(self.run_cli(*args).returncode,2)
            self.assertEqual(before,(output/'selection-report.json').read_bytes())


if __name__=='__main__':
    unittest.main()
