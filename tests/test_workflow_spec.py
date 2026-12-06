"""Independent delivery choices and shared contracts; no host/EDA/build claims."""

import copy
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from codesign_agent.planner import build_plan, PlanningError
from codesign_agent.spec import design_contract, validate


ROOT = Path(__file__).resolve().parents[1]


def example(name="hardware_reference"):
    return json.loads((ROOT / "examples/workflow" / (name + ".json")).read_text(encoding="utf-8"))


class WorkflowSpecTests(unittest.TestCase):
    def assert_rejected(self, data, code, status="invalid"):
        report = validate(data)
        self.assertEqual(report["status"], status, report)
        self.assertIn(code, {f["code"] for f in report["findings"]}, report)
        with self.assertRaises(ValueError):
            design_contract(data)

    def test_four_combinations_preserve_choices_without_claiming_execution(self):
        for name, generate, reference in (
                ("hardware_only", False, False), ("hardware_reference", False, True),
                ("codesign", True, False), ("adapt_reference", True, True)):
            with self.subTest(name=name):
                data = example(name)
                before = copy.deepcopy(data)
                report = validate(data)
                self.assertEqual(report["status"], "spec_checks_passed", report)
                contract = design_contract(data)
                self.assertEqual(contract["contract_version"], "0.2")
                self.assertIs(contract["workflow"]["generate_firmware"], generate)
                self.assertEqual(contract["workflow"]["reference_source"] is not None, reference)
                self.assertEqual(contract["interface_bindings"], data["interface_bindings"])
                self.assertEqual(contract["firmware"], data["firmware"])
                self.assertTrue(all(v == "not_run" for v in contract["checks_not_run"].values()))
                self.assertEqual(data, before)

    def test_adapt_can_deliver_only_hardware_and_unspecified_is_not_a_grant(self):
        data = example()
        data["project"]["mode"] = "adapt_firmware"
        data["workflow"]["reference_modification"] = "unspecified"
        self.assertEqual(validate(data)["status"], "spec_checks_passed")
        contract = design_contract(data)
        self.assertEqual(contract["workflow"]["reference_modification"], "unspecified")
        self.assertIsNone(contract["firmware"])

    def test_mode_and_output_conflicts_are_rejected(self):
        for name, mode in (("codesign", "hardware_only"), ("hardware_only", "codesign")):
            data = example(name)
            data["project"]["mode"] = mode
            self.assert_rejected(data, "MODE_CONFLICT")
        data = example("hardware_only")
        data["firmware"] = {"framework_fact": "framework"}
        self.assert_rejected(data, "FIRMWARE_OUTPUT_CONFLICT")
        data = example("codesign")
        data["firmware"] = None
        self.assert_rejected(data, "FIRMWARE_REQUIRED", "blocked")

    def test_reference_and_permission_consistency(self):
        for policy in ("allowed", "forbidden", "unspecified"):
            data = example()
            data["workflow"]["reference_modification"] = policy
            self.assertEqual(validate(data)["status"], "spec_checks_passed")
        data["workflow"]["reference_modification"] = None
        self.assert_rejected(data, "REFERENCE_POLICY_REQUIRED", "blocked")
        data = example("hardware_only")
        data["workflow"]["reference_modification"] = "allowed"
        self.assert_rejected(data, "REFERENCE_POLICY_CONFLICT")
        data = example("codesign")
        data["project"]["mode"] = "adapt_firmware"
        self.assert_rejected(data, "FIRMWARE_REFERENCE", "blocked")
        data = example()
        data["workflow"]["reference_source"] = "missing"
        self.assert_rejected(data, "MISSING_REFERENCE")
        data["workflow"]["reference_source"] = "requirement"
        self.assert_rejected(data, "REFERENCE_KIND")

    def test_three_entries_and_locked_hardware_references(self):
        for entry, locks in (("product_goal", []), ("existing_hardware", ["main", "output"]),
                             ("mixed", ["output"])):
            data = example()
            data["workflow"].update(entry=entry, locked_components=locks)
            self.assertEqual(validate(data)["status"], "spec_checks_passed")
            self.assertEqual(design_contract(data)["workflow"]["locked_components"], locks)
        data["workflow"]["locked_components"] = ["missing"]
        self.assert_rejected(data, "MISSING_REFERENCE")
        data["workflow"]["locked_components"] = ["output", "output"]
        self.assert_rejected(data, "DUPLICATE_REFERENCE")
        data["workflow"]["locked_components"] = []
        self.assert_rejected(data, "LOCKED_HARDWARE_REQUIRED", "blocked")
        data["workflow"].update(entry="product_goal", locked_components=["output"])
        self.assert_rejected(data, "ENTRY_CONFLICT")

    def test_shared_bindings_still_checked_without_firmware_delivery(self):
        data = example()
        data["interface_bindings"] = []
        self.assert_rejected(data, "MISSING_BINDING", "blocked")
        data = example()
        data["interface_bindings"][0]["controller_pin"] = "device_in"
        self.assert_rejected(data, "BINDING_PIN")
        data = example()
        data["interface_bindings"][0]["net"] = "missing"
        self.assert_rejected(data, "MISSING_REFERENCE")

    def test_unresolved_delivery_blocks_and_boolean_is_strict(self):
        data = example()
        data["workflow"]["generate_firmware"] = None
        self.assert_rejected(data, "FIRMWARE_DECISION_REQUIRED", "blocked")
        for value in (0, 1, "false", [], {}):
            data["workflow"]["generate_firmware"] = value
            self.assert_rejected(data, "STRUCTURE")

    def test_no_implicit_schema_migration_or_permission_default(self):
        data = example()
        del data["workflow"]["reference_modification"]
        self.assert_rejected(data, "STRUCTURE")
        data = example()
        data["spec_version"] = "0.1"
        self.assert_rejected(data, "STRUCTURE")
        data = example("codesign")
        data["firmware"]["reference_source"] = None
        self.assert_rejected(data, "STRUCTURE")

    def test_hardware_planner_keeps_reference_and_locks_without_broadening_scope(self):
        data = json.loads((ROOT / "examples/hardware/s3_gpio_breakout.json").read_text(encoding="utf-8"))
        data["spec_version"] = "0.2"
        data["sources"].append({"id": "ref_code", "kind": "reference", "description": "Planner test only; not verified source code."})
        data["workflow"] = {"entry": "mixed", "locked_components": [data["components"][0]["id"]],
                            "generate_firmware": False, "reference_source": "ref_code",
                            "reference_modification": "forbidden"}
        pins = {p["id"]: p for p in data["pins"]}
        main = data["components"][0]["id"]
        data["interface_bindings"] = [
            {"symbol": "OUTPUT_" + str(i), "net": n["id"],
             "controller_pin": next(p for p in n["pins"] if pins[p]["component"] == main)}
            for i, n in enumerate(data["nets"])]
        plan = build_plan(data)
        self.assertEqual(plan["contract"]["workflow"], data["workflow"])
        self.assertEqual(plan["contract"]["interface_bindings"], data["interface_bindings"])
        self.assertEqual(plan["module_configuration"]["firmware_status"], "not_generated")
        data["project"]["mode"] = "codesign"
        data["workflow"]["generate_firmware"] = True
        data["firmware"] = {"framework_fact": data["components"][0]["model_fact"]}
        with self.assertRaisesRegex(PlanningError, "UNSUPPORTED_MODE"):
            build_plan(data)

    def test_cli_exports_reference_and_interface_without_creating_firmware(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "checked"
            run = subprocess.run([sys.executable, "-m", "codesign_agent", "validate",
                                  str(ROOT / "examples/workflow/hardware_reference.json"), "--output", str(output)],
                                 cwd=ROOT, capture_output=True, encoding="utf-8",
                                 env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            self.assertEqual(run.returncode, 0, run.stderr)
            contract = json.loads((output / "design-contract.json").read_text(encoding="utf-8"))
            self.assertIsNone(contract["firmware"])
            self.assertEqual(contract["workflow"]["reference_modification"], "forbidden")
            with (output / "interfaces.csv").open(encoding="utf-8-sig", newline="") as handle:
                self.assertEqual(list(csv.DictReader(handle))[0]["interface_symbols"], "OUTPUT_ENABLE")
            self.assertEqual({p.name for p in output.iterdir()},
                             {"report.json", "report.md", "design-contract.json", "interfaces.csv"})


if __name__ == "__main__":
    unittest.main()
