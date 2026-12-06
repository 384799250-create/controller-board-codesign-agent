import copy
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/behavior/reference-console"
EVIDENCE = ROOT / "artifacts/behavior/2026-12-06-reference-console"
module_spec = importlib.util.spec_from_file_location("reference_console_verifier", CASE / "verify.py")
verifier = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(verifier)


class ReferenceConsoleTests(unittest.TestCase):
    def profile(self):
        return json.loads((CASE / "reference-analysis.json").read_text(encoding="utf-8"))["profile"]

    def test_original_source_and_hardware_only_reference_case(self):
        result = verifier.verify(EVIDENCE)
        self.assertEqual(result["source_files_unchanged"], 28)
        self.assertEqual(result["firmware_generation"], "not_requested")
        self.assertEqual(result["firmware_build"], "not_run")
        self.assertEqual(result["nets"], 10)

    def test_usb_profile_is_not_silently_substituted_with_uart(self):
        profile = self.profile()
        profile["transport"] = "usb_serial_jtag"
        with self.assertRaisesRegex(ValueError, "Unsupported reference transport"):
            verifier.verify(EVIDENCE, profile=profile)

    def test_custom_uart_pins_conflict_with_fixed_board(self):
        profile = self.profile()
        profile["uart"].update(tx_gpio=17, rx_gpio=18)
        with self.assertRaisesRegex(ValueError, "UART profile does not match"):
            verifier.verify(EVIDENCE, profile=profile)

    def test_reference_byte_change_in_scratch_copy_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence"
            shutil.copytree(EVIDENCE / "source", evidence / "source", copy_function=shutil.copyfile)
            for name in ("source-manifest.json", "reference-before.json"):
                shutil.copyfile(EVIDENCE / name, evidence / name)
            path = evidence / "source/examples/system/console/basic/main/console_example_main.c"
            path.write_bytes(path.read_bytes() + b"\n/* intentional mutation in a test copy */\n")
            with self.assertRaisesRegex(ValueError, "Reference source changed"):
                verifier.reference_guard(evidence)
        self.assertEqual(len(verifier.reference_guard(EVIDENCE)[1]), 28)

    def test_reference_modification_permission_cannot_be_dropped(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory)
            for name in ("hardware.json", "acceptance.json", "reference-analysis.json"):
                shutil.copyfile(CASE / name, case / name)
            spec = json.loads((case / "hardware.json").read_text(encoding="utf-8"))
            spec["workflow"]["reference_modification"] = "allowed"
            (case / "hardware.json").write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Independent reference/output/permission choices changed"):
                verifier.verify(EVIDENCE, case=case)

    def test_default_flash_profile_is_not_replaced_by_prior_firmware_config(self):
        profile = self.profile()
        profile["declared_flash_bytes"] = 16777216
        with self.assertRaisesRegex(ValueError, "analyzed upstream defaults"):
            verifier.verify(EVIDENCE, profile=profile)


if __name__ == "__main__":
    unittest.main()
