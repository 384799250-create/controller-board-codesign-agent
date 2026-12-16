"""Replay both real JLCEDA exports. Alter only temporary inputs."""

import csv
import runpy
import shutil
import tempfile
import unittest
from copy import deepcopy
from io import StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from codesign_agent import assembly_archive as archive
from codesign_agent import assembly_cam as cam
from codesign_agent import assembly_delta as delta
from codesign_agent import assembly_parts as parts
from codesign_agent import (
    assembly_report,
    assembly_review,
    bench,
    devkit_probe,
    pcb_test,
    scope_archive,
    workflow_bench,
    workflow_scope,
)
from codesign_agent import workflow_assembly as stage
from codesign_agent.production import inspect_candidate, read_json
from codesign_agent.workflow import Store, validate

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/behavior"
ART = ROOT / "artifacts/behavior"
inputs = runpy.run_path(str(DEMO / "pcb-assembly/inspect_board.py"))["inputs"]


class Sources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m, _, ipc, cls.bom, cls.cpl, path, _ = inputs("kit")
        files = {f["role"]: m.parent / f["path"] for f in read_json(m)["files"]}
        cls.pcb = files["pcb_native"]
        cls.raw = cam.load(files)
        cls.native = pcb_test.decode_native(cls.pcb)
        cls.netlist = read_json(files["pcb_netlist"])
        cls.folder = path.parent
        cls.review = read_json(path)
        cls.current = inspect_candidate(cls.review["candidate"], cls.folder)
        cls.frame = dict(cls.review["candidate"]["coordinate_frame"], panel=False)
        audit, links = devkit_probe.audit(cls.native, files["gerber"], ipc)
        cls.sites = {p["uid"]: p for p in bench.geometry(cls.native, audit, links)["points"]}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def test_native_origin_pin_one_layer_rotation_and_mixed_units(self):
        for col, value in (
            ("Mid X", "12.701mm"),
            ("Ref Y", "12.826mm"),
            ("Pad X", "10.796mm"),
            ("Pad Y", "10.121mm"),
            ("Rotation", "180"),
            ("Layer", "B"),
            ("SMD", "No"),
            ("Pins", "9"),
            ("Pad X", "425mil"),
        ):
            with self.subTest(col=col, value=value):
                rows = parts.table(self.cpl, parts.CPL)
                next(x for x in rows if x["Designator"] == "U1")[col] = value
                path = self.tmp / "cpl.tsv"
                with path.open("w", encoding="utf-16", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=rows[0], delimiter="\t")
                    writer.writeheader()
                    writer.writerows(rows)
                with self.assertRaises(ValueError):
                    parts.reconcile(self.native, self.netlist, self.bom, path, self.current, self.frame)

    def test_bom_exact_value_supplier_part_and_quantity(self):
        for old, new in (
            ("C34565", "C34566"),
            ("LM75BD,118", "LM75BD,119"),
            ("4.7kΩ", "47kΩ"),
            ("3\t2\t", "3\t1\t"),
            ("R1,R2", "R1,R1"),
            ("R0603", "R0402"),
            ("NXP(恩智浦)", "NXP"),
        ):
            body = self.bom.read_text("utf-16")
            self.assertIn(old, body)
            bad = self.tmp / "bom.tsv"
            bad.write_text(body.replace(old, new), encoding="utf-16")
            with self.subTest(old=old), self.assertRaises(ValueError):
                parts.reconcile(self.native, self.netlist, bad, self.cpl, self.current, self.frame)

    def test_reject_retranslated_or_reallocated_cpl(self):
        for key, value in (("x", "27.3"), ("group", "cpl_tht"), ("rotation", "180"), ("layer", "Bottom")):
            normalized = deepcopy(self.current)
            normalized["cpl"]["U1"][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Normalized placement"):
                parts.reconcile(self.native, self.netlist, self.bom, self.cpl, normalized, self.frame)

    def test_review_contract(self):
        for key in ("baseline", "question", "file", "locks"):
            data = deepcopy(self.review)
            if key == "baseline":
                data["baseline"]["candidate_sha256"] = "0" * 64
            if key == "question":
                data["candidate"]["issues"][0]["question"] = "已自行确认"
            if key == "file":
                data["candidate"]["files"][-1]["role"] = "firmware_image"
            if key == "locks":
                data["candidate"]["part_locks"].pop()
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Unsupported assembly"):
                assembly_review.proposal_contract(data, False, self.folder)
        path = shutil.copytree(self.folder, self.tmp / "review")
        p = path / "payload/smd/jlc-smd.csv"
        p.write_bytes(p.read_bytes().replace(b"Top,0", b"Top,360"))
        with self.assertRaisesRegex(ValueError, "Noncanonical review rotation"):
            assembly_review.proposal_contract(self.review, False, path)

    def test_gerber_objects_even_when_centers_still_match(self):
        flash = "G01X1079500Y1012190D03*"
        for layer, old, new in (
            (".GTP", flash, ""),
            (".GTP", flash, flash + "\n" + flash),
            (".GTP", flash, flash.replace("1079500", "1079600")),
            (".GTP", "0.5684X1.95021", "0.5684X1.95521"),
            (".GTP", "G36*", "G99*"),
            (".GTP", flash, flash + "\nG01X2100000Y900000D03*"),
            (".GTS", flash, ""),
            (".GBS", "1.8016*%", "1.7916*%"),
            (".GBS", "G01X762000Y317500D03*", ""),
        ):
            self.assertIn(old, self.raw[layer])
            raw = {**self.raw, layer: self.raw[layer].replace(old, new, 1)}
            with self.subTest(layer=layer, new=new), self.assertRaises(ValueError):
                cam.openings(raw, self.pcb, self.native, self.sites)

    def test_changed_native_fill_and_legend(self):
        src = self.pcb.read_text("utf-8-sig")
        dst = self.tmp / "altered.epcb2"
        dst.write_text(src.replace("15.552,17.716", "15.652,17.716"), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Contour"):
            cam.openings(self.raw, dst, self.native, self.sites)
        dst.write_text(src.replace('"text":"SCL"', '"text":"SDA"'), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "J1.3"):
            delta.validate_labels(dst, self.native)


class Inspection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.kit = archive.prepare(*inputs("kit"), cls.root / "kit")
        cls.en = archive.prepare(*inputs("en"), cls.root / "en")
        cls.base = cls.root / "base"
        runpy.run_path(str(DEMO / "pcb-electrical/workflow.py"))["build"]("kit", cls.base)
        cls.flow = shutil.copytree(cls.base, cls.root / "flow")
        store = Store(cls.flow)
        cls.plan = ART / "2026-12-13-pcb-bench/kit"
        cls.capture = cls.root / "trace"
        scope_archive.replay(
            read_json(cls.plan / "plan.json"),
            ART / "2026-12-13-pcb-electrical/kit",
            "bus-width",
            cls.capture,
        )
        workflow_bench.import_plan(store, cls.plan, 13)
        workflow_scope.import_captures(store, [cls.capture], 14)
        stage.import_assembly(store, cls.root / "kit", 15)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def test_controller_pin_one_and_distinct_thermal_segments(self):
        r = self.en
        u = r["parts"]["U1"]
        self.assertEqual((u["lcsc"], u["physical_pads"], u["pin_numbers"]), ("C2913201", 49, 41))
        self.assertEqual(u["review_mid_mm"], [40, 47.56])
        self.assertEqual(u["review_pin1_mm"], [31.249954, 56.454953])
        self.assertEqual((r["frame"]["cam_files"], r["frame"]["pth"], r["frame"]["tabs"]), (10, 70, 6))
        self.assertEqual(r["frame"]["panel_drc"], "not_run")
        ground = [p for p in r["pads"] if p["label"].startswith("U1.41#")]
        for k in ("uid", "label", "ipc_line"):
            self.assertEqual(len({p[k] for p in ground}), 9)
        self.assertTrue(all(p["net"] == "GND" and p["probe_rows"] and p["paste"] for p in ground))
        self.assertEqual(
            r["stats"]["thermal"],
            {
                "segments": 9,
                "holes": 16,
                "top_mask_exposed": 0,
                "bottom_mask_exposed": 0,
                "paste_on_holes": 0,
                "envelope_coverage_pct": 53.24736,
            },
        )

    def test_extension_pin_one_through_holes_and_no_fictitious_panel(self):
        r = self.kit
        self.assertFalse(r["frame"]["panel"])
        u = r["parts"]["U1"]
        self.assertEqual(
            (u["mpn"], u["lcsc"], u["pin1_net"], u["pin1_mm"]),
            ("LM75BD,118", "C34565", "SDA", [10.795, 10.1219]),
        )
        headers = [p for p in r["pads"] if p["ref"] == "J1"]
        self.assertEqual(len(headers), 4)
        self.assertTrue(all(p["paste"] is None and "back_mask" in p for p in headers))
        self.assertEqual([p["label"] for p in headers if p["shape"] == "RECT"], ["J1.1"])

    def test_outputs_and_delta(self):
        for tag, r, counts, changes in (
            ("en", self.en, (13, 79, 67, 14, 12), [("J2.1", "U1.4", "U1.6"), ("J2.3", "U1.6", "U1.4")]),
            ("kit", self.kit, (5, 18, 14, 4, 4), [("U1.7", "J1.4", "J1.1")]),
        ):
            s = r["stats"]
            self.assertEqual(
                (
                    *[s[k] for k in ("parts", "pads", "top_paste", "custom_paste")],
                    len(s["overhangs"]["mask"]),
                ),
                counts,
            )
            self.assertFalse(r["manufacturing_release"])
            self.assertEqual(r["physical"], "not_run")
            d = r["comparison"]
            self.assertEqual([(i["pin"], i["before"], i["now"]) for i in d["changed"]], changes)
            self.assertTrue(d["indistinguishable_silk"])
            self.assertIn("丝印无法区分", assembly_report.markdown(r))
            for action in ("added", "removed"):
                self.assertTrue(d["copper"][".GTL"][action])
                self.assertFalse(d["copper"][".GBL"][action])
            folder = self.root / tag
            saved = read_json(folder / "assembly.json")
            self.assertEqual(assembly_report.files(saved), assembly_report.files(r))
            archive.read_bound(folder / archive.SNAPSHOT, saved)
            rows = list(csv.DictReader(StringIO((folder / "pads.csv").read_text("utf-8-sig"))))
            self.assertEqual([row["焊盘 UID"] for row in rows], [p["uid"] for p in r["pads"]])
        self.assertEqual(
            {p["label"] for p in self.en["pads"] if "copper" in p["flags"] and "mask" not in p["flags"]},
            {"C1.1", "C1.2"},
        )

    def test_reject_swapped_archive_and_edited_export(self):
        path = shutil.copytree(self.root / "kit", self.tmp / "bad")
        (path / "review.md").write_text("改写", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "review.md"):
            archive.verify(path)
        with self.assertRaisesRegex(ValueError, "source basis"):
            archive.read_bound(path / archive.SNAPSHOT, self.en)
        bad = self.tmp / "bad.zip"
        with ZipFile(path / archive.SNAPSHOT) as src, ZipFile(bad, "x", ZIP_DEFLATED) as dst:
            for n in src.namelist():
                dst.writestr(
                    "review/replacement.bin" if n.endswith("/jlc-smd.csv") and "/baseline/" in n else n,
                    src.read(n),
                )
        with self.assertRaisesRegex(ValueError, "Unexpected or missing"):
            archive.unpack(bad, self.tmp / "mismatch")

    def test_baseline_contacts_outside_the_changed_signal(self):
        pads = self.kit["pads"]
        now = {p["label"]: p["net"] or p["label"] for p in pads}
        old = {**now, "U1.7": "GND"}
        for k, v in (("U1.3", "GND"), ("U1.2", "SDA"), ("R1.1", "GND"), ("U1.7", "VDD33")):
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "Baseline CAM"):
                delta.check_networks({**old, k: v}, now, pads, False)

    def test_history_and_expiry(self):
        for area, current in (
            ("mechanical", False),
            ("assembly", False),
            ("firmware", True),
            ("documentation", True),
        ):
            store = Store(shutil.copytree(self.flow, self.tmp / area))
            self.assertNotIn("assembly", [s["id"] for s in store.load(15)["stages"]])
            state = store.change(
                {"stage": "assembly", "areas": [area], "base_revision": 16, "note": "试验", "configuration": None}
            )
            self.assertEqual(store.load(15)["captures"], state["captures"])
            self.assertEqual(
                next(s for s in state["stages"] if s["id"] == "assembly")["status"],
                "blocked" if current else "stale",
            )
            if not current:
                with self.assertRaises(ValueError):
                    stage.import_assembly(store, self.root / "kit", 17)
            self.assertTrue(stage.data(store, 16)["historical"])

    def test_assembly_before_scope_preserves_version(self):
        store = Store(shutil.copytree(self.base, self.tmp / "early"))
        stage.import_assembly(store, self.root / "kit", 13)
        workflow_bench.import_plan(store, self.plan, 14)
        saved = workflow_scope.import_captures(store, [self.capture], 15)
        self.assertEqual(saved["workflow_version"], "0.6")
        self.assertEqual(workflow_scope.check_stored(store)["counts"]["total"], 1)
        self.assertTrue(stage.check_stored(store)["verified"])

    def test_replaced_proposal_and_false_external_evidence(self):
        store = Store(shutil.copytree(self.flow, self.tmp / "replace"))
        state = store.load()
        proof = deepcopy(stage.current(state)["evidence"][0])
        proof["kind"] = "factory_reply"
        row = next(s for s in state["stages"] if s["id"] == "manufacturing")
        row["evidence"].append(proof)
        with self.assertRaisesRegex(ValueError, "cannot certify"):
            validate(state, store.root)
        saved = store.record(
            {
                "stage": "manufacturing",
                "base_revision": 16,
                "status": "blocked",
                "note": "撤回提案",
                "blockers": ["待更新"],
                "evidence": [],
            },
            store.root,
        )
        self.assertEqual(next(s for s in saved["stages"] if s["id"] == "assembly")["status"], "stale")
        with self.assertRaises(ValueError):
            stage.bind(saved, store.root, self.kit)
