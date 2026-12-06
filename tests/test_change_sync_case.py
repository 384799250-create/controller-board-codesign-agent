"""Actual revision evidence must not be replaced by stale successful artifacts."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/behavior/change-sync"
EVIDENCE = ROOT / "artifacts/behavior/2026-12-06-change-sync"
spec = importlib.util.spec_from_file_location("change_case_verifier", CASE / "verify.py")
verifier = importlib.util.module_from_spec(spec);spec.loader.exec_module(verifier)


class ChangeCaseTests(unittest.TestCase):
    def test_current_revision_matches_fresh_hardware_and_build(self):
        result = verifier.verify(EVIDENCE)
        self.assertEqual(result["output_gpios"], [6,5,4,7])
        self.assertEqual(result["changed_eda_nets"], ["OUT_1","OUT_3"])
        self.assertEqual(result["baseline_locked_components_retained"], 6)
        self.assertEqual(result["firmware_build"], "passed")

    def test_previous_header_in_new_source_copy_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory) / "case"
            shutil.copytree(CASE,case,ignore=shutil.ignore_patterns(".pio","sdkconfig.n16r8*","__pycache__"))
            shutil.copyfile(EVIDENCE / "baseline-artifacts/board_config.h",case / "firmware/src/board_config.h")
            with self.assertRaisesRegex(ValueError,"pin differs from contract"):
                verifier.verify(EVIDENCE,case)

    def test_previous_netlist_in_new_evidence_copy_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence";shutil.copytree(EVIDENCE,evidence,copy_function=shutil.copyfile)
            shutil.copyfile(EVIDENCE / "baseline-artifacts/netlist.enet",evidence / "generated/exports/netlist.enet")
            with self.assertRaisesRegex(ValueError,"Actual EDA wiring changed"):
                verifier.verify(evidence)

    def test_previous_binary_cannot_inherit_new_build_success(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence";shutil.copytree(EVIDENCE,evidence,copy_function=shutil.copyfile)
            shutil.copyfile(EVIDENCE / "baseline-artifacts/firmware.bin",evidence / "compiled/firmware.bin")
            with self.assertRaisesRegex(ValueError,"Compiled artifact changed"):
                verifier.verify(evidence)

    def test_previous_interface_csv_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence";shutil.copytree(EVIDENCE,evidence,copy_function=shutil.copyfile)
            shutil.copyfile(ROOT / "artifacts/behavior/2026-12-06-reference-console-adapt/validation-fixed/interfaces.csv",evidence / "validation/interfaces.csv")
            with self.assertRaisesRegex(ValueError,"interface table is stale"):
                verifier.verify(evidence)


if __name__ == "__main__":
    unittest.main()
