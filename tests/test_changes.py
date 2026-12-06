"""Revision gates protect the supplied baseline before any EDA side effects."""
import copy
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from codesign_agent.changes import compare_specs
from codesign_agent.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/behavior/change-sync"


def example(name="design.json"):
    return json.loads((CASE / name).read_text(encoding="utf-8"))


class RevisionTests(unittest.TestCase):
    def test_allowed_remap_keeps_locks_and_invalidates_real_checks(self):
        old, new = example("baseline.json"), example()
        before = copy.deepcopy((old, new))
        report = compare_specs(old, new)
        self.assertEqual(report["status"], "change_ready")
        self.assertEqual({b["symbol"] for b in report["binding_changes"]}, {"OUTPUT_1", "OUTPUT_3"})
        self.assertTrue(all(c["retained"] for c in report["locked_components"]))
        self.assertEqual(len(report["locked_components"]), 6)
        self.assertIn("build_target_firmware", report["required_actions"])
        self.assertIn("schematic_drc_format_and_reopen", report["required_actions"])
        self.assertEqual(report["affected_functions"], [old["functions"][0]["id"]])
        self.assertTrue(all(v == "not_run" for v in report["checks_not_run"].values()))
        self.assertEqual((old, new), before)

    def test_same_model_fact_id_with_changed_value_is_blocked(self):
        old, new = example("baseline.json"), example()
        next(f for f in new["facts"] if f["id"] == "selected_model")["value"] = "ESP32-S3-WROOM-1-N8R8"
        report = compare_specs(old, new)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("LOCKED_IDENTITY_CHANGED", {f["code"] for f in report["findings"]})

    def test_model_fact_indirection_cannot_bypass_lock(self):
        old, new = example("baseline.json"), example()
        fact = copy.deepcopy(next(f for f in new["facts"] if f["id"] == "selected_model"))
        fact.update(id="alternative_model", value="ESP32-S3-WROOM-1-N8R8")
        new["facts"].append(fact)
        next(c for c in new["components"] if c["id"] == "controller")["model_fact"] = fact["id"]
        self.assertIn("LOCKED_IDENTITY_CHANGED", {f["code"] for f in compare_specs(old, new)["findings"]})

    def test_equal_resolved_model_can_use_a_different_fact_id(self):
        old, new = example("baseline.json"), example()
        fact = copy.deepcopy(next(f for f in new["facts"] if f["id"] == "selected_model"));fact["id"] = "same_model"
        new["facts"].append(fact)
        next(c for c in new["components"] if c["id"] == "controller")["model_fact"] = "same_model"
        self.assertEqual(compare_specs(old, new)["status"], "change_ready")

    def test_candidate_cannot_drop_baseline_lock(self):
        old, new = example("baseline.json"), example()
        new["workflow"]["locked_components"].remove("controller")
        self.assertIn("BASELINE_LOCK_REMOVED", {f["code"] for f in compare_specs(old, new)["findings"]})

    def test_deleting_a_locked_part_even_with_valid_new_topology_is_blocked(self):
        old, new = example("baseline.json"), example()
        new["components"] = [c for c in new["components"] if c["id"] != "pulldown_1"]
        deleted = {p["id"] for p in new["pins"] if p["component"] == "pulldown_1"}
        new["pins"] = [p for p in new["pins"] if p["id"] not in deleted]
        for net in new["nets"]:net["pins"] = [p for p in net["pins"] if p not in deleted]
        for function in new["functions"]:function["components"].remove("pulldown_1")
        new["workflow"]["locked_components"].remove("pulldown_1")
        self.assertIn("LOCKED_COMPONENT_REMOVED", {f["code"] for f in compare_specs(old, new)["findings"]})

    def test_reordering_records_and_locks_does_not_invalidate_checks(self):
        old, new = example("baseline.json"), example("baseline.json")
        for key in ("sources", "facts", "components", "rails", "pins", "nets", "functions", "interface_bindings"):
            new[key].reverse()
        new["workflow"]["locked_components"].reverse()
        for net in new["nets"]:net["pins"].reverse()
        report = compare_specs(old, new)
        self.assertEqual(report["status"], "unchanged")
        self.assertEqual(report["required_actions"], [])

    def test_invalid_or_legacy_inputs_do_not_silently_migrate(self):
        old, new = example("baseline.json"), example();new["interface_bindings"] = []
        self.assertEqual(compare_specs(old, new)["status"], "blocked")
        legacy = json.loads((ROOT / "examples/hardware/s3_gpio_breakout.json").read_text(encoding="utf-8"))
        self.assertIn("REVISION_V02_REQUIRED", {f["code"] for f in compare_specs(legacy, example())["findings"]})

    def test_hardware_only_revision_does_not_schedule_firmware(self):
        report = compare_specs(example("baseline-hardware.json"), example("hardware.json"))
        self.assertEqual(report["status"], "change_ready")
        self.assertNotIn("build_target_firmware", report["required_actions"])

    def test_cli_records_raw_input_identity_and_preserves_output(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "changes"
            args = ["changes", str(CASE / "design.json"), "--baseline", str(CASE / "baseline.json"), "--output", str(out)]
            self.assertEqual(main(args), 0)
            report = json.loads((out / "change-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["baseline_input_sha256"], hashlib.sha256((CASE / "baseline.json").read_bytes()).hexdigest())
            before = (out / "change-report.json").read_bytes()
            self.assertEqual(main(args), 2)
            self.assertEqual((out / "change-report.json").read_bytes(), before)

    def test_generation_gate_rejects_before_eda_is_called(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory);candidate = example("hardware.json")
            next(f for f in candidate["facts"] if f["id"] == "selected_model")["value"] = "ESP32-S3-WROOM-1-N8R8"
            spec = base / "candidate.json";spec.write_text(json.dumps(candidate), encoding="utf-8")
            with patch("codesign_agent.eda_runner.generate") as generate:
                result = main(["generate", str(spec), "--baseline", str(CASE / "baseline-hardware.json"),
                               "--cli", str(base / "nonexistent-cli.exe"), "--output", str(base / "blocked")])
            self.assertEqual(result, 1);generate.assert_not_called()
            self.assertEqual({p.name for p in (base / "blocked").iterdir()}, {"change-report.json", "change-report.md"})

    def test_plan_accepts_valid_baseline_and_records_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "plan"
            self.assertEqual(main(["plan", str(CASE / "hardware.json"), "--baseline", str(CASE / "baseline-hardware.json"), "--output", str(out)]), 0)
            plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
            self.assertIn("U1.6", plan["nets"]["OUT_1"])
            self.assertIn("U1.4", plan["nets"]["OUT_3"])
            self.assertEqual(json.loads((out / "change-report.json").read_text(encoding="utf-8"))["status"], "change_ready")


if __name__ == "__main__":
    unittest.main()
