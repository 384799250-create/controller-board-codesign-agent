import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from codesign_agent.eda_runner import EdaError, generate
from codesign_agent.planner import PlanningError, build_plan
from codesign_agent.spec import validate


ROOT = Path(__file__).resolve().parents[1]


def example():
    return json.loads((ROOT / 'examples/hardware/s3_gpio_breakout.json').read_text(encoding='utf-8'))


def fact(data, name):
    return next(f for f in data['facts'] if f['id'] == name)


class PlannerTests(unittest.TestCase):
    def rejects(self, data, code):
        with self.assertRaisesRegex(PlanningError, code):
            build_plan(data)

    def test_real_plan_and_changed_gpio_use_physical_module_pin(self):
        data = example()
        plan = build_plan(data)
        self.assertEqual(len(plan['parts']), 9)
        self.assertEqual(plan['nets']['OUT_A'], ['U1.4', 'J2.1'])
        self.assertEqual(plan['nets']['UART_RX'], ['U1.36', 'J3.4'])
        data['pins'][0]['name'] = 'IO6'
        changed = build_plan(data)
        self.assertEqual(changed['nets']['OUT_A'], ['U1.6', 'J2.1'])
        for net in plan['nets'].keys() - {'OUT_A'}:
            self.assertEqual(plan['nets'][net], changed['nets'][net])

    def test_unavailable_reserved_and_unsupported_gpio_block(self):
        for name, code in [('GPIO35', 'PSRAM_PIN'), ('GPIO36', 'PSRAM_PIN'),
                           ('GPIO37', 'PSRAM_PIN'), ('GPIO0', 'RESERVED_PIN'),
                           ('GPIO19', 'RESERVED_PIN'), ('GPIO99', 'UNSUPPORTED_GPIO')]:
            with self.subTest(name=name):
                data = example()
                data['pins'][0]['name'] = name
                self.rejects(data, code)

    def test_physical_alias_conflict(self):
        data = example()
        data['pins'][1]['name'] = 'IO4'
        self.assertEqual(validate(data)['status'], 'spec_checks_passed')
        self.rejects(data, 'GPIO_ALIAS_CONFLICT')

    def test_wrong_model_is_not_fuzzy_matched(self):
        data = example()
        fact(data, 'module_model')['value'] = 'ESP32-S3-WROOM-1U-N8R8'
        self.rejects(data, 'UNSUPPORTED_MODEL')

    def test_test_fixture_cannot_become_real_engineering(self):
        data = example()
        data['project']['purpose'] = 'test_fixture'
        self.rejects(data, 'SYNTHETIC_SPEC')
        data = example()
        data['sources'][0]['kind'] = 'test_fixture'
        self.rejects(data, 'SPEC_GATE')

    def test_declared_wider_supply_cannot_override_datasheet(self):
        data = example()
        fact(data, 'supply_range')['value'] = {'min_v': 4.8, 'max_v': 5.2}
        fact(data, 'allowed_supply')['value'] = {'min_v': 3.0, 'max_v': 5.5}
        self.assertEqual(validate(data)['status'], 'spec_checks_passed')
        self.rejects(data, 'MODULE_SUPPLY_RANGE')

    def test_low_supply_and_external_load_rejected(self):
        data = example()
        fact(data, 'supply_capacity_ma')['value'] = 400
        fact(data, 'module_budget_ma')['value'] = 300
        self.rejects(data, 'MODULE_SUPPLY_CAPACITY')
        data = example()
        fact(data, 'header_budget_ma')['value'] = 20
        self.rejects(data, 'LOAD_SCOPE')

    def test_unmapped_pin_and_empty_function_net_coverage(self):
        data = example()
        extra = copy.deepcopy(data['pins'][0])
        extra.update(id='extra', name='GPIO6')
        data['pins'].append(extra)
        self.rejects(data, 'UNMAPPED_PINS')
        data = example()
        data['functions'][0]['nets'] = ['out_a']
        self.rejects(data, 'UNUSED_NET')

    def test_fixed_and_casefold_net_collisions(self):
        for new_id, code in [('VDD33', 'RESERVED_NET'), ('OUT_B', 'NET_ALIAS_CONFLICT')]:
            data = example()
            data['nets'][0]['id'] = new_id
            data['functions'][0]['nets'][0] = new_id
            self.rejects(data, code)

    def test_constraints_cannot_be_silently_ignored(self):
        data = example()
        data['constraints']['cost_fact'] = 'behavior'
        self.rejects(data, 'UNSUPPORTED_CONSTRAINT')

    def test_firmware_mode_cannot_be_silently_ignored(self):
        data = example()
        data['project']['mode'] = 'codesign'
        data['firmware'] = {'framework_fact':'module_model', 'reference_source':None,
                            'bindings':[{'symbol':'OUT_A', 'net':'out_a', 'controller_pin':'gpio_a'},
                                        {'symbol':'OUT_B', 'net':'out_b', 'controller_pin':'gpio_b'}]}
        self.assertEqual(validate(data)['status'], 'spec_checks_passed')
        self.rejects(data, 'UNSUPPORTED_MODE')


class RunnerTests(unittest.TestCase):
    def test_unsupported_input_never_starts_editor(self):
        data = example()
        data['pins'][0]['name'] = 'GPIO35'
        with tempfile.TemporaryDirectory() as temp, patch('codesign_agent.eda_runner.Client') as client:
            with self.assertRaises(PlanningError):
                generate(data, 'irrelevant', Path(temp)/'result')
            client.assert_not_called()
            self.assertFalse((Path(temp)/'result').exists())

    def test_missing_cli_writes_failure_report(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)/'result'
            with self.assertRaises(EdaError):
                generate(example(), Path(temp)/'missing.exe', output)
            report = json.loads((output/'generation-report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['status'], 'failed')
            self.assertEqual(report['checks']['eda'], 'not_run')
            self.assertEqual(report['session_cleanup'], 'passed')

    def test_failure_closes_only_owned_session(self):
        with tempfile.TemporaryDirectory() as temp, patch('codesign_agent.eda_runner.Client') as client_class:
            client = client_class.return_value
            def call(name, args):
                if name == 'doctor-before':
                    return {'connected':True, 'versionMatch':True}
                if name == 'open':
                    return {'sessionId':'owned'}
                if name == 'doctor':
                    raise EdaError('simulated bridge failure')
                if name == 'cleanup-session':
                    self.assertEqual(args, ['session','close','--session','owned','--destroy','true'])
                    return {}
                self.fail('Unexpected editor operation: '+name)
            client.call.side_effect = call
            output = Path(temp)/'result'
            with self.assertRaisesRegex(EdaError, 'simulated'):
                generate(example(), 'mock.exe', output)
            self.assertEqual(client.call.call_count, 4)
            report = json.loads((output/'generation-report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['status'], 'failed')
            self.assertEqual(report['session_cleanup'], 'passed')


if __name__ == '__main__':
    unittest.main()
