"""Bounded reference adaptation checks; no device or SDK execution in these tests."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/behavior/reference-console-adapt"
EVIDENCE = ROOT / "artifacts/behavior/2026-12-06-reference-console-adapt"
spec = importlib.util.spec_from_file_location("reference_adapt_verifier", CASE / "verify.py")
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class ReferenceAdaptTests(unittest.TestCase):
    def test_real_adaptation_artifacts_and_original_reference(self):
        result = verifier.verify(EVIDENCE)
        self.assertEqual(result["reference_originals_unchanged"], 28)
        self.assertEqual(result["firmware_build"], "passed")
        self.assertEqual(result["physical_runtime"], "not_run")
        self.assertEqual(result["firmware_bytes"], 866816)

    def test_reference_permission_cannot_be_inherited_from_previous_readonly_case(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory)
            shutil.copyfile(CASE / "acceptance.json", case / "acceptance.json")
            shutil.copyfile(CASE / "design.json", case / "design.json")
            shutil.copyfile(CASE / "hardware.json", case / "hardware.json")
            value = json.loads((case / "design.json").read_text(encoding="utf-8"))
            value["workflow"]["reference_modification"] = "forbidden"
            (case / "design.json").write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "modification permission missing"):
                verifier.verify(EVIDENCE, case)

    def test_changed_pin_in_delivery_copy_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory) / "case"
            shutil.copytree(CASE, case, ignore=shutil.ignore_patterns(".pio", "sdkconfig.n16r8*", "__pycache__"))
            header = case / "firmware/src/board_config.h"
            header.write_text(header.read_text(encoding="utf-8").replace("BOARD_OUTPUT_1_GPIO 4", "BOARD_OUTPUT_1_GPIO 17"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pin differs from contract"):
                verifier.verify(EVIDENCE, case)

    def test_actual_sdk_from_previous_no_console_case_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence"
            shutil.copytree(EVIDENCE, evidence, copy_function=shutil.copyfile)
            config = evidence / "compiled/sdkconfig.resolved.txt"
            config.write_text(config.read_text(encoding="utf-8").replace("CONFIG_ESP_CONSOLE_UART_DEFAULT=y", "CONFIG_ESP_CONSOLE_NONE=y"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Actual SDK mismatch"):
                verifier.verify(evidence)

    def test_binary_byte_change_in_scratch_copy_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence"
            shutil.copytree(EVIDENCE, evidence, copy_function=shutil.copyfile)
            image = evidence / "compiled/firmware.bin"
            image.write_bytes(image.read_bytes() + b"corruption")
            with self.assertRaisesRegex(ValueError, "Compiled artifact changed"):
                verifier.verify(evidence)

    def test_original_upstream_byte_change_in_scratch_copy_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "evidence"
            shutil.copytree(EVIDENCE / "reference-source", evidence / "reference-source", copy_function=shutil.copyfile)
            for name in ("source-manifest.json", "reference-before.json"):
                shutil.copyfile(EVIDENCE / name, evidence / name)
            source = evidence / "reference-source/examples/system/console/basic/main/console_example_main.c"
            source.write_bytes(source.read_bytes() + b"\n/* intentional test-copy change */\n")
            with self.assertRaisesRegex(ValueError, "Original reference changed"):
                verifier.original_guard(evidence)
        self.assertEqual(len(verifier.original_guard(EVIDENCE)["files"]), 28)


if __name__ == "__main__":
    unittest.main()
