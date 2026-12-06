import copy
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from codesign_agent.__main__ import read_spec
from codesign_agent.spec import design_contract, validate


ROOT = Path(__file__).resolve().parents[1]


def example():
    return json.loads((ROOT / "examples/specs/normal.json").read_text(encoding="utf-8"))


def fact(data, key):
    return next(item for item in data["facts"] if item["id"] == key)


class SpecTests(unittest.TestCase):
    def assert_code(self, data, code):
        report = validate(data)
        self.assertIn(code, {item["code"] for item in report["findings"]}, report)
        self.assertNotEqual(report["status"], "spec_checks_passed")
        with self.assertRaises(ValueError):
            design_contract(data)
        return report

    def test_codesign_accepts_no_reference_and_keeps_other_checks_not_run(self):
        data = example()
        report = validate(data)
        self.assertEqual(report["status"], "spec_checks_passed", report)
        self.assertEqual(report["checks"]["firmware_build"], "not_run")
        self.assertEqual(report["checks"]["eda"], "not_run")
        contract = design_contract(data)
        self.assertEqual(contract["nets"], data["nets"])
        self.assertIsNone(contract["firmware"]["reference_source"])
        self.assertEqual(contract["basis"], "declared_spec_only")

    def test_hardware_only_and_adapt_modes_have_distinct_requirements(self):
        data = example()
        data["project"]["mode"] = "hardware_only"
        self.assert_code(data, "MODE_CONFLICT")
        data["firmware"] = None
        self.assertEqual(validate(data)["status"], "spec_checks_passed")
        self.assertIsNone(design_contract(data)["firmware"])
        data = example()
        data["project"]["mode"] = "adapt_firmware"
        self.assert_code(data, "FIRMWARE_REFERENCE")
        data["sources"].append({"id": "firmware_doc", "kind": "reference", "description": "合成接口说明"})
        data["firmware"]["reference_source"] = "firmware_doc"
        self.assertEqual(validate(data)["status"], "spec_checks_passed")

    def test_unknown_and_proposed_facts_block_without_fabricated_values(self):
        for status in ("unknown", "proposed"):
            with self.subTest(status=status):
                data = example()
                model = fact(data, "peripheral_model")
                model.update(status=status, question="提供准确型号或数据手册。")
                if status == "unknown":
                    model["value"] = None
                report = self.assert_code(data, "UNRESOLVED_FACT")
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(model["status"], status)

    def test_pin_reuse_and_physical_aliases_are_detected(self):
        data = example()
        extra = copy.deepcopy(data["pins"][1])
        extra["id"] = "second_input"
        extra["name"] = "OTHER"
        data["pins"].append(extra)
        data["nets"].append({"id": "other_net", "kind": "signal", "pins": ["main_out", "second_input"]})
        self.assert_code(data, "PIN_REUSE")
        alias = copy.deepcopy(data["pins"][0])
        alias["id"] = "alias"
        data["pins"].append(alias)
        self.assert_code(data, "PHYSICAL_PIN_ALIAS")

    def test_driver_and_signal_voltage_conflicts_are_detected(self):
        data = example()
        data["pins"][1]["direction"] = "output"
        self.assert_code(data, "MULTIPLE_DRIVERS")
        data["pins"][0]["direction"] = "input"
        data["pins"][1]["direction"] = "input"
        self.assert_code(data, "NO_DRIVER")
        data = example()
        data["facts"].append({"id": "v5", "value": {"min_v": 4.5, "max_v": 5.5},
                              "status": "confirmed", "sources": ["fixture"], "question": None})
        data["pins"][0]["voltage_fact"] = "v5"
        self.assert_code(data, "VOLTAGE_RANGE")

    def test_power_and_resource_budgets(self):
        data = example()
        fact(data, "capacity_ma")["value"] = 119
        self.assert_code(data, "POWER_BUDGET")
        fact(data, "capacity_ma")["value"] = 120
        self.assertEqual(validate(data)["status"], "spec_checks_passed")
        fact(data, "channel_demand")["value"] = 2
        self.assert_code(data, "RESOURCE_BUDGET")

    def test_supply_range_checked_without_explicit_power_pins(self):
        data = example()
        fact(data, "v33")["value"] = {"min_v": 4.8, "max_v": 5.2}
        self.assert_code(data, "SUPPLY_VOLTAGE")

    def test_binding_errors_and_missing_interfaces(self):
        data = example()
        binding = data["firmware"]["bindings"][0]
        binding["controller_pin"] = "device_in"
        self.assert_code(data, "BINDING_PIN")
        binding["net"] = "missing"
        self.assert_code(data, "MISSING_REFERENCE")
        data = example()
        data["firmware"]["bindings"] = []
        self.assert_code(data, "MISSING_BINDING")
        data["firmware"] = None
        self.assert_code(data, "FIRMWARE_REQUIRED")

    def test_fact_provenance_and_fixture_separation(self):
        data = example()
        fact(data, "controller_model")["sources"] = []
        self.assert_code(data, "MISSING_EVIDENCE")
        fact(data, "controller_model")["sources"] = ["nonexistent"]
        self.assert_code(data, "MISSING_REFERENCE")
        data = example()
        data["project"]["purpose"] = "design"
        self.assert_code(data, "FIXTURE_IN_DESIGN")
        model = fact(data, "controller_model")
        model["status"] = "unknown"
        self.assert_code(data, "UNKNOWN_HAS_VALUE")
        model["value"] = None
        self.assert_code(data, "MISSING_QUESTION")

    def test_malformed_values_and_unknown_keys_do_not_crash(self):
        samples = [[], None, {"spec_version": "0.1"}]
        for key, value in (("pins", None), ("firmware", []), ("project", {"mode": []})):
            data = example()
            data[key] = value
            samples.append(data)
        data = example()
        data["pretend_drc_passed"] = True
        samples.append(data)
        for value in samples:
            with self.subTest(value=type(value).__name__):
                self.assert_code(value, "STRUCTURE")
        for invalid in (True, -1, float("inf"), float("nan"), "100", 10**400):
            data = example()
            fact(data, "capacity_ma")["value"] = invalid
            report = validate(data)
            self.assertEqual(report["status"], "invalid", report)

    def test_reference_duplicates_and_function_scope(self):
        data = example()
        data["components"].append(copy.deepcopy(data["components"][1]))
        self.assert_code(data, "DUPLICATE_ID")
        data = example()
        data["nets"][0]["pins"].append("main_out")
        self.assert_code(data, "DUPLICATE_REFERENCE")
        data = example()
        data["functions"][0]["components"] = ["main"]
        self.assert_code(data, "FUNCTION_SCOPE")
        data["functions"] = []
        self.assert_code(data, "NO_FUNCTION")

    def test_read_spec_rejects_duplicate_json_keys_and_nonfinite_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for content in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', 'null junk'):
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_spec(path)


class CliTests(unittest.TestCase):
    def run_cli(self, data, directory, name="result"):
        spec = Path(directory) / "spec.json"
        spec.write_text(json.dumps(data), encoding="utf-8")
        output = Path(directory) / name
        run = subprocess.run([sys.executable, "-m", "codesign_agent", "validate", str(spec), "--output", str(output)],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                             env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return run, output

    def test_success_exports_consistent_contract_and_interfaces(self):
        with tempfile.TemporaryDirectory() as directory:
            run, output = self.run_cli(example(), directory)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["input_sha256"]), 64)
            contract = json.loads((output / "design-contract.json").read_text(encoding="utf-8"))
            self.assertEqual(contract["nets"][0]["pins"], ["main_out", "device_in"])
            with (output / "interfaces.csv").open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["firmware_symbols"], "OUTPUT_ENABLE")
            self.assertEqual(rows[0]["pin_name"], "OUT_A")
            self.assertEqual(rows[1]["firmware_symbols"], "")

    def test_blocked_and_invalid_never_export_design_artifacts(self):
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as directory:
                data = example()
                if invalid:
                    fact(data, "capacity_ma")["value"] = 1
                else:
                    fact(data, "peripheral_model").update(status="unknown", value=None, question="请补充型号")
                run, output = self.run_cli(data, directory)
                self.assertEqual(run.returncode, 2 if invalid else 1, run.stderr)
                self.assertTrue((output / "report.json").exists())
                self.assertFalse((output / "design-contract.json").exists())
                self.assertFalse((output / "interfaces.csv").exists())

    def test_existing_output_refused_and_csv_formulas_escaped(self):
        with tempfile.TemporaryDirectory() as directory:
            data = example()
            data["pins"][0]["name"] = "=1+1"
            first, output = self.run_cli(data, directory)
            self.assertEqual(first.returncode, 0, first.stderr)
            before = (output / "report.json").read_bytes()
            second, _ = self.run_cli(data, directory)
            self.assertEqual(second.returncode, 2)
            self.assertEqual((output / "report.json").read_bytes(), before)
            with (output / "interfaces.csv").open(encoding="utf-8-sig", newline="") as handle:
                self.assertEqual(list(csv.DictReader(handle))[0]["pin_name"], "'=1+1")


if __name__ == "__main__":
    unittest.main()
