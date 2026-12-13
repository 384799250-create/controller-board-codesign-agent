"""Cross the actual JLCEDA export, fixed UART and firmware writer boundaries."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from codesign_agent.changes import compare_specs
from codesign_agent.interfaces import output_caption
from codesign_agent.planner import build_plan
from codesign_agent.spec import design_contract, validate

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/behavior/mixed-controller"
ARCHIVE = ROOT / "artifacts/behavior/2026-12-06-mixed-controller"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Interfaces(unittest.TestCase):
    def setUp(self):
        self.base = read(CASE / "hardware.json")

    def test_locked_connector_cannot_swap_pin_signal_or_net(self):
        for kind in ("pin", "signal", "net"):
            with self.subTest(kind=kind):
                new = deepcopy(self.base)
                if kind == "pin":
                    contacts = [r for r in new["pins"] if r["component"] == "output_header"]
                    contacts[0]["name"], contacts[1]["name"] = contacts[1]["name"], contacts[0]["name"]
                elif kind == "signal":
                    a, b = new["interface_bindings"][:2]
                    a["symbol"], b["symbol"] = b["symbol"], a["symbol"]
                else:
                    for net in new["nets"]:
                        net["pins"] = [{"contact_1": "contact_2", "contact_2": "contact_1"}.get(i, i) for i in net["pins"]]
                result = compare_specs(self.base, new)
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(len(result["contact_changes"]), 2)
                self.assertIn("LOCKED_CONTACT_CHANGED", {f["code"] for f in result["findings"]})
                self.assertEqual(result, json.loads(json.dumps(result)))

    def test_explicit_lock_can_protect_internal_gpio_without_freezing_all_routes(self):
        case = CASE.parent / "change-sync"
        before, after = read(case / "baseline.json"), read(case / "design.json")
        lock = dict(component="output_header", pin="1", net="out_1", symbol="OUTPUT_1",
                    direction="output", source="benchmark_request")
        before["endpoint_locks"] = [lock]
        after["endpoint_locks"] = [deepcopy(lock)]
        self.assertEqual(design_contract(before)["endpoint_locks"], [lock])
        self.assertEqual(compare_specs(before, after)["status"], "change_ready")
        before["endpoint_locks"].append(dict(lock, component="controller", pin="GPIO4"))
        result = compare_specs(before, after)
        self.assertIn("ENDPOINT_LOCK_REMOVED", {f["code"] for f in result["findings"]})
        after["endpoint_locks"] = deepcopy(before["endpoint_locks"])
        self.assertIn("LOCKED_ENDPOINT_MISMATCH", {f["code"] for f in validate(after)["findings"]})

    def test_uart_partial_or_invalid_facts_block_comparison_and_planning(self):
        for key, value in [("uart_rx_gpio", 17), ("uart_tx_gpio", 17), ("uart_tx_gpio", 43.0),
                           ("uart_baud", True), ("uart_baud", 0), ("uart_rx_gpio", None)]:
            with self.subTest(key=key, value=value):
                changed = deepcopy(self.base)
                row = next(r for r in changed["facts"] if r["id"] == key)
                if value is None:
                    changed["facts"].remove(row)
                else:
                    row["value"] = value
                self.assertEqual(compare_specs(self.base, changed)["status"], "blocked")
                with self.assertRaises(ValueError):
                    build_plan(changed)

    def test_caption_marks_only_real_outputs(self):
        self.assertEqual(output_caption([dict(header_pin="3", gpio=6)]), "J2: 1=NC / 2=NC / 3=IO6 / 4=NC")
        two = read(ROOT / "artifacts/behavior/2026-12-12-reassessment/n8r2/hardware.json")
        self.assertEqual(build_plan(two)["output_caption"], "J2: 1=NC / 2=IO7 / 3=NC / 4=IO5")
        self.assertEqual(build_plan(self.base)["output_caption"], "J2: 1=IO4 / 2=IO5 / 3=IO6 / 4=IO7")


class FirmwareWrite(unittest.TestCase):
    def test_bad_inputs_never_overwrite_header_even_with_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "firmware/sync_contract.py"
            header = script.parent / "src/board_config.h"
            header.parent.mkdir(parents=True)
            shutil.copyfile(CASE / "firmware/sync_contract.py", script)
            shutil.copyfile(CASE / "firmware/src/logic_control.h", header.with_name("logic_control.h"))
            netlist = root / "exports/netlist.enet"
            netlist.parent.mkdir()
            sdk = root / "sdkconfig"
            for issue in ("gpio", "baud", "tx_alias", "extra", "io_alias", "part", "sdk", None):
                with self.subTest(issue=issue):
                    data = read(CASE / "design.json")
                    export = read(ARCHIVE / "generated/exports/netlist.enet")
                    cfg = (ARCHIVE / "compiled/sdkconfig.resolved.txt").read_text(encoding="utf-8")
                    parts = {c["props"]["Designator"]: c for c in export["components"].values()}
                    pins = {p["number"]: p for p in parts["U1"]["pinInfoMap"].values()}
                    if issue == "gpio":
                        next(r for r in data["facts"] if r["id"] == "uart_tx_gpio")["value"] = 17
                    elif issue == "baud":
                        next(r for r in data["facts"] if r["id"] == "uart_baud")["value"] = 9600
                    elif issue == "tx_alias":
                        pins["37"]["name"] = "IO17"
                    elif issue == "extra":
                        pins["10"]["net"] = "UART_TX"
                    elif issue == "io_alias":
                        pins["4"]["name"] = "IO14"
                    elif issue == "part":
                        parts["J2"]["props"]["Supplier Part"] = "C1"
                    elif issue == "sdk":
                        cfg = cfg.replace("CONFIG_SPIRAM_MODE_OCT=y", "CONFIG_SPIRAM_MODE_OCT=n")
                    sdk.write_text(cfg, encoding="utf-8")
                    netlist.write_text(json.dumps(export), encoding="utf-8")
                    (root / "design.json").write_text(json.dumps(data), encoding="utf-8")
                    header.write_bytes(b"untouched")
                    result = subprocess.run([sys.executable, "-X", "utf8", str(script), "--write",
                        "--hardware-output", str(root), "--sdkconfig", str(sdk)], cwd=root,
                        env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, encoding="utf-8")
                    if issue:
                        self.assertEqual(result.returncode, 1, result.stdout)
                        self.assertIn("Interface sync blocked:", result.stderr)
                        self.assertEqual(header.read_bytes(), b"untouched")
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(header.read_text(), (CASE / "firmware/src/board_config.h").read_text())
