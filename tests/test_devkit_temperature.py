"""Cross-check the purchased board, actual daughterboard and linked runtime artifacts."""

import runpy
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from codesign_agent.devkit import bus_limits
from codesign_agent.devkit_board import layout_identity
from codesign_agent.devkit_firmware import (
    PCB_INPUTS,
    profile,
    verify_build,
    verify_hardware,
)
from codesign_agent.devkit_probe import check_points
from codesign_agent.logic_image import verify_merged
from codesign_agent.native_revision import document, revision_plans
from codesign_agent.pcb_test import decode_native, native_consistency
from codesign_agent.planner import build_plan
from codesign_agent.production import read_json, sha, write_json
from codesign_agent.simulation import check, fingerprint, inspect
from codesign_agent.spec import validate
from codesign_agent.workflow import Store, import_simulation
from codesign_agent.workflow import validate as workflow_validate

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/behavior/devkit-temperature"
ARC = ROOT / "artifacts/behavior/2026-12-13-devkit-temperature"
HW = ARC / "revision"
READY = CASE / "ready"
SPEC = read_json(CASE / "design.json")
INITIAL = read_json(CASE / "initial.json")
SESSION = read_json(READY / "session.json")


def change(key, value, base=SPEC):
    spec = deepcopy(base)
    next(f for f in spec["facts"] if f["id"] == key)["value"] = value
    return spec


def item(rows, key):
    return next(row for row in rows if row["id"] == key)


class ExpansionTests(unittest.TestCase):
    def test_exact_purchased_controller_is_not_a_bom_part(self):
        plan = build_plan(SPEC)
        self.assertEqual(plan["purchased"]["controller"], "ESP32-S3-DevKitC-1-N16R8")
        self.assertEqual(
            {p["designator"]: p["lcsc_id"] for p in plan["parts"]},
            dict(U1="C34565", J1="C492403", R1="C23162", R2="C23162", C1="C14663"),
        )
        self.assertNotIn("U1.3", sum(plan["nets"].values(), []))
        self.assertEqual(plan["i2c"]["budget"]["rise_30_70_ns"], 603.32)

    def test_revision_and_resources_must_match(self):
        for key, value in (
            ("kit_model", "ESP32-S3-WROOM-1-N16R8"),
            ("board_revision", "v1.0"),
            ("a0", True),
            ("a1", False),
            ("flash_mib", 8),
            ("psram_mib", 2),
            ("line_pf", 300),
            ("frequency_hz", 400000),
            ("external_pullups", [10000]),
            ("internal_pullups", True),
            ("power_input", "5v"),
            ("signalling", "push_pull"),
            ("cable_mm", 101),
            ("cable_mm", True),
            ("reserved_addresses", [0x49]),
            ("reserved_addresses", [0x48, 0x48]),
            ("address_7bit", 0x92),
        ):
            with self.subTest(key=key, value=value):
                self.assertNotEqual(validate(change(key, value))["status"], "spec_checks_passed")
        self.assertNotEqual(
            validate(change("reserved_addresses", [0x48], INITIAL))["status"], "spec_checks_passed"
        )

    def test_pin_order_or_reserved_gpio_cannot_move(self):
        for gpio in (0, 3, 9, 19, 35, 36, 37, 38, 43, 44, 45, 46):
            data = deepcopy(SPEC)
            item(data["facts"], "harness")["value"]["2"]["gpio"] = gpio
            self.assertNotEqual(validate(data)["status"], "spec_checks_passed")
        data = deepcopy(SPEC)
        a, b = [item(data["nets"], net)["pins"] for net in ("SDA", "SCL")]
        i, k = a.index("sensor_1"), b.index("sensor_2")
        a[i], b[k] = b[k], a[i]
        self.assertNotEqual(validate(data)["status"], "spec_checks_passed")

    def test_limits_are_independent(self):
        params = dict(
            supply=dict(min_v=3.2, max_v=3.4),
            budget_ma=3,
            capacitance_pf=150,
            frequency_hz=100000,
            pull_up=4700,
            tolerance_pct=1,
        )
        for key, value, reason in (
            ("capacitance_pf", 300, "rise"),
            ("pull_up", 820, "sink"),
            ("budget_ma", 1.5, "power"),
            ("tolerance_pct", True, "tolerance"),
            ("budget_ma", float("nan"), "budget"),
        ):
            with self.assertRaisesRegex(ValueError, reason):
                bus_limits(**{**params, key: value})

    def test_hardware_only_with_read_only_reference_keeps_75mm_caption(self):
        data = read_json(ARC / "hardware-only-75mm/input.json")
        self.assertIn("75 mm", build_plan(data)["annotations"][-1][0])
        for option in ("unspecified", "forbidden", "allowed"):
            data["workflow"]["reference_modification"] = option
            self.assertEqual(validate(data)["status"], "spec_checks_passed")
            with self.assertRaisesRegex(ValueError, "explicit new firmware"):
                profile(data, None, None)
        data["workflow"]["reference_source"] = None
        self.assertNotEqual(validate(data)["status"], "spec_checks_passed")

    def test_behavior_change_cannot_get_the_old_firmware(self):
        data = change("behavior", "Send temperature three times per second.")
        with self.assertRaisesRegex(ValueError, "behavior outside"):
            profile(data, None, None)
        with self.assertRaisesRegex(ValueError, "Only LM75B"):
            revision_plans(INITIAL, change("cable_mm", 80), pcb=True)

    def test_real_native_revision_and_pending_state(self):
        result = runpy.run_path(str(CASE / "verify.py"))["replay"]()
        self.assertEqual((result["retained_tracks"], result["eco_drc_counts"]), (27, [5, 0]))
        self.assertEqual(
            (result["agent_wokwi"], result["user"], result["production"]), ("not_run", "pending", "blocked")
        )

    def test_swap_elf_or_binary_between_addresses(self):
        app48, app49 = [ARC / ("app" + v) / "build-proof" for v in ("48", "49")]
        for app, elf in ((app48, app49), (app49, app48), (app48, app48)):
            with self.assertRaisesRegex(ValueError, "different ELF|GPIO table differs"):
                verify_merged(
                    (elf / "compiled/firmware.elf").read_bytes(),
                    (app / "firmware-merged.bin").read_bytes(),
                    [8, 9, 73, 100000],
                    expansion=True,
                )
        with self.assertRaisesRegex(ValueError, "source"):
            verify_build([8, 9, 73, 100000], ARC / "app48/firmware", app49)

    def test_layout_accepts_reversed_ends_but_not_changed_width_or_lost_lock(self):
        board = HW / PCB_INPUTS["pcb_native"]
        records = document(board, "PCB", decode_native(board)["pcb_uuid"])
        plan = build_plan(SPEC)
        line = next(v for v in layout_identity(records, plan).values() if v["netName"] == "SDA")
        for axis in "XY":
            a, b = "start" + axis, "end" + axis
            line[a], line[b] = line[b], line[a]
        self.assertEqual(len(layout_identity(records, plan)), 28)
        line["width"] += 1
        with self.assertRaisesRegex(ValueError, "copper"):
            layout_identity(records, plan)
        line["width"] -= 1
        j1 = next(v for (k, _), v in records.items() if k == "COMPONENT" and v and v["locked"])
        j1["locked"] = False
        with self.assertRaisesRegex(ValueError, "lock: J1"):
            layout_identity(records, plan)

    def test_oval_zero_hole_exception_does_not_hide_drilling(self):
        native = decode_native(HW / PCB_INPUTS["pcb_native"])
        sensor = next(c for c in native["components"] if c["designator"] == "U1")
        sensor["pads"][0]["hole"]["width"] = 1
        with self.assertRaisesRegex(ValueError, "hole/readback"):
            native_consistency(
                native,
                read_json(HW / PCB_INPUTS["pcb_readback"]),
                read_json(HW / PCB_INPUTS["pcb_netlist"]),
                expansion=True,
            )


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.snapshot = self.root / "ready"
        self.record = deepcopy(SESSION)

    def replace_in_snapshot(self, role, update, message):
        if not self.snapshot.exists():
            shutil.copytree(READY, self.snapshot)
        c = self.record["candidate"]
        row = item(c["files"], role)
        path = self.snapshot / row["path"]
        old = path.read_bytes()
        path.write_bytes(update(old))
        row["sha256"] = sha(path)
        self.record["candidate_sha256"] = fingerprint(c)
        with self.assertRaisesRegex(ValueError, message):
            check(self.record, self.snapshot)
        path.write_bytes(old)
        self.record = deepcopy(SESSION)

    def test_scenario_model_or_physical_gap_cannot_disappear(self):
        for field in ("coverage", "models", "scenarios", "mappings"):
            candidate = deepcopy(SESSION["candidate"])
            candidate[field].pop()
            with self.assertRaisesRegex(ValueError, "coverage"):
                inspect(candidate, READY)
        c = deepcopy(SESSION["candidate"])
        c["files"] = [r for r in c["files"] if not r["name"].endswith("PCB1.epcb2")]
        with self.assertRaisesRegex(ValueError, "Incomplete JLCEDA"):
            inspect(c, READY)

    def test_changed_wires_chip_or_firmware_rejected_even_with_fresh_hashes(self):
        self.replace_in_snapshot("diagram", lambda b: b.replace(b'"esp:8"', b'"esp:9"'), "open or short")
        self.replace_in_snapshot("chip_source", lambda b: b + b"\n// unreviewed", "chip artifact")
        self.replace_in_snapshot("chip_binary", lambda b: b[:-4], "chip artifact")
        self.replace_in_snapshot(
            "firmware", lambda b: (ARC / "app48/build-proof/firmware-merged.bin").read_bytes(), "merged image"
        )

    def test_empty_manifest_and_stale_lock_report(self):
        copy = self.root / "hw"
        shutil.copytree(READY / "project/hardware", copy)
        manifest = read_json(copy / "pcb-test-manifest.json")
        write_json(copy / "pcb-test-manifest.json", dict(manifest, files=[]))
        with self.assertRaisesRegex(ValueError, "manifest"):
            verify_hardware(SPEC, copy)
        rb = read_json(copy / PCB_INPUTS["pcb_readback"])
        next(c for c in rb["components"] if c["designator"] == "J1")["locked"] = False
        write_json(copy / PCB_INPUTS["pcb_readback"], rb)
        for row in manifest["files"]:
            row["sha256"] = sha(copy / row["path"])
        write_json(copy / "pcb-test-manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "lock"):
            verify_hardware(SPEC, copy)

    def test_tamper_both_native_and_readable_tables(self):
        copy = self.root / "hw"
        shutil.copytree(READY / "project/hardware", copy)
        release = copy / "pcb/release"
        for name, old, new, reason in (
            ("bom", "C34565", "C34566", "BOM identity"),
            ("placement", "8.32mm", "7.62mm", "pin-1"),
            ("placement", '"No"', '"Yes"', "placement type"),
        ):
            path = release / (name + ".tsv")
            data = path.read_bytes().decode("utf-16")
            self.assertIn(old, data)
            for encoding, suffix in (("utf-16", ".tsv"), ("utf-8-sig", "-utf8.tsv")):
                (release / (name + suffix)).write_bytes(data.replace(old, new).encode(encoding))
            with self.assertRaisesRegex(ValueError, reason):
                verify_hardware(SPEC, copy)
            for file in (path, release / (name + "-utf8.tsv")):
                shutil.copyfile(HW / "pcb/release" / file.name, file)

    def test_mismatched_ipc_probe_list(self):
        ipc = self.root / "probe.ipc"
        content = (HW / "pcb/release/ipc356.ipc").read_text(encoding="utf-8-sig")
        self.assertIn("327SDA", content)
        ipc.write_text(content.replace("327SDA", "327SCL", 1), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "IPC-D-356A pad"):
            check_points(decode_native(HW / PCB_INPUTS["pcb_native"]), HW / PCB_INPUTS["gerber"], ipc)


class ArtworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from codesign_agent import artwork, devkit_cam
        except ModuleNotFoundError as e:
            raise unittest.SkipTest("Requires Shapely") from e
        cls.art = artwork
        cls.cam = devkit_cam
        cls.files = {k: HW / v for k, v in PCB_INPUTS.items()}
        cls.raw = devkit_cam.layers(cls.files)[0]

    def test_without_pillow_offline_svg_survives_but_eda_release_is_blocked(self):
        from codesign_agent.devkit_board import check_preview_tools

        with tempfile.TemporaryDirectory() as tmp, patch.dict("sys.modules", {"PIL": None}):
            target = Path(tmp) / "actual.svg"
            self.cam.render(target, self.files, 0x49)
            self.assertIn("0x49", target.read_text(encoding="utf-8"))
            self.assertEqual(target.read_text(encoding="utf-8").count("<circle "), 11)
            self.assertFalse(target.with_suffix(".png").exists())
            with self.assertRaisesRegex(ValueError, "Pillow"):
                check_preview_tools()

    def test_mask_must_define_one_macro_and_unique_apertures(self):
        text = self.raw["Gerber_TopSolderMaskLayer.GTS"]
        macro = next(line for line in text.splitlines() if line.startswith("%AM"))
        for bad in (
            text.replace(macro, ""),
            text.replace(macro, macro + "\n" + macro),
            text.replace("%ADD11", "%ADD10"),
        ):
            with self.assertRaisesRegex(ValueError, "macro|aperture"):
                self.art.mask_geometry(bad)

    def test_open_contour_cannot_be_filled_implicitly(self):
        with self.assertRaisesRegex(ValueError, "Open Gerber contour"):
            self.art.copper(
                "%FSLAX45Y45*%\n%MOMM*%\nG36*\nG01X0Y0D02*\nG01X100000Y0D01*\nG01X0Y100000D01*\nG37*\nM02*"
            )

    def test_archive_pair_does_not_hide_bad_drills_or_paste(self):
        for name, old, new, reason in (
            ("Drill_PTH_Through.DRL", "T02C1.10002", "T02C1.05002", "hole diameter"),
            ("Drill_PTH_Through.DRL", "M30", "X7.62Y3.175\nM30", "Repeated drill hit"),
            ("Drill_PTH_Through.DRL", ";TYPE=PLATED", ";TYPE=NON_PLATED", "plating"),
            ("Gerber_TopPasteMaskLayer.GTP", "0.5684X1.95021", "0.59X1.95021", "aperture shape"),
            ("Gerber_TopSolderMaskLayer.GTS", "%ADD14O,0.67", "%ADD14O,0.60", "aperture shape"),
        ):
            with self.subTest(name=name, old=old), tempfile.TemporaryDirectory() as tmp:
                files = dict(self.files)
                self.assertIn(old, self.raw[name])
                for role in ("fabrication", "gerber"):
                    path = Path(tmp) / files[role].name
                    with ZipFile(files[role]) as src, ZipFile(path, "w") as out:
                        for f in src.namelist():
                            raw = src.read(f)
                            if f == name:
                                raw = raw.replace(old.encode(), new.encode())
                            out.writestr(f, raw)
                    files[role] = path
                with self.assertRaisesRegex(ValueError, reason):
                    self.cam.verify(
                        files,
                        decode_native(files["pcb_native"]),
                        read_json(files["pcb_readback"]),
                        read_json(files["pcb_netlist"]),
                    )


class ExpansionWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name) / "flow"
        runpy.run_path(str(CASE / "workflow.py"))["make"](cls.root)
        cls.store = Store(cls.root)

    def test_old_kit_revision_and_evidence_cannot_be_relabelled(self):
        old, current = self.store.load(1), self.store.load()
        for stage, reason in (
            ("circuit", "circuit evidence"),
            ("pcb", "PCB address"),
            ("firmware", "Firmware address"),
            ("manufacturing", "Manufacturing review"),
        ):
            bad = deepcopy(current)
            item(bad["stages"], stage)["evidence"] = item(old["stages"], stage)["evidence"]
            with self.assertRaisesRegex(ValueError, reason):
                workflow_validate(bad, self.root)
        current["delivery"]["purchased"][0]["revision"] = "v1.0"
        with self.assertRaisesRegex(ValueError, "locked purchased board"):
            workflow_validate(current, self.root)

    def test_manufacturing_requires_the_actual_pcb_check_and_release_report(self):
        from codesign_agent.workflow import _check_expansion_review

        state = self.store.load()
        block = item(state["stages"], "manufacturing")
        board = read_json(HW / "pcb-check/pcb-test-report.json")
        sources = board["source_files_sha256"]
        args = (self.root, "kit_temp", sources, sha(HW / "pcb-check/pcb-test-report.json"))
        with self.assertRaisesRegex(ValueError, "current manufacturing review"):
            _check_expansion_review(dict(block, status="completed", evidence=[]), *args)
        with self.assertRaisesRegex(ValueError, "Incomplete expansion"):
            _check_expansion_review(dict(block, status="completed"), *args)
        with self.assertRaisesRegex(ValueError, "another PCB revision"):
            _check_expansion_review(block, *args[:-1], sources["pcb_readback"])

    def test_standalone_schematic_can_precede_pcb_but_not_substitute_for_it(self):
        state = self.store.load(1)
        file = ARC / "schematic/generation-report.json"
        copied = self.store._copy_evidence(
            [dict(path=str(file), sha256=sha(file), kind="tool_execution", description="Initial sheet")], ROOT
        )
        item(state["stages"], "circuit")["evidence"] = copied
        with self.assertRaisesRegex(ValueError, "current sheet"):
            workflow_validate(state, self.root)
        item(state["stages"], "pcb")["status"] = "pending"
        workflow_validate(state, self.root)

    def test_not_run_and_no_feedback_cannot_complete(self):
        state = self.store.load()
        self.assertEqual(item(state["stages"], "user_test")["status"], "pending")
        item(state["stages"], "agent_test").update(status="completed", blockers=[])
        with self.assertRaisesRegex(ValueError, "not bound"):
            workflow_validate(state, self.root)
        for actor in ("agent", "user"):
            with self.assertRaisesRegex(ValueError, "No actual"):
                import_simulation(self.store, READY / "session.json", actor, 12)
        self.assertEqual(self.store.load()["revision"], 12)

    def test_historical_only_elf_rechecked_after_reload(self):
        state = self.store.view(2)["state"]
        row = item(state["stages"], "firmware")
        self.assertEqual(row["status"], "stale")
        elf = self.root / next(e["path"] for e in row["evidence"] if e["path"].endswith(".elf"))
        original = elf.read_bytes()
        try:
            elf.write_bytes(b"not an ELF")
            with self.assertRaisesRegex(ValueError, "evidence changed"):
                self.store.view()
        finally:
            elf.write_bytes(original)
        self.assertEqual(len(self.store.view()["history"]), 12)
