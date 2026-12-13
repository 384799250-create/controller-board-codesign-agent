"""Use actual board exports and altered temporary copies. No instrument or approval is simulated."""

import csv
import json
import runpy
import shutil
import tempfile
import threading
import unittest
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from codesign_agent import bench
from codesign_agent import bench_archive as arch
from codesign_agent import workflow_bench as wb
from codesign_agent.devkit_probe import audit
from codesign_agent.pcb_test import decode_native
from codesign_agent.production import dump, read_json, sha, write_json
from codesign_agent.workflow import Store, preview, validate
from codesign_agent.workflow_web import server

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/behavior"
KIT = ROOT / "artifacts/behavior/2026-12-13-devkit-temperature"
inputs = runpy.run_path(str(DEMO / "pcb-bench/prepare.py"))["inputs"]


def board(tag):
    m, _, ipc, *_ = inputs(tag)
    paths = {item["role"]: m.parent / item["path"] for item in read_json(m)["files"]}
    return decode_native(paths["pcb_native"]), paths["gerber"], ipc


class ProbeRecords(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.native, self.gerber, self.ipc = board("en")

    def change(self, op):
        with ZipFile(self.gerber) as z:
            data = json.loads(z.read("FlyingProbeTesting.json"))
        op(data)
        for i, row in enumerate(data["pins"]["rows"], 1):
            row[0] = i
        path = self.root / "changed.zip"
        with ZipFile(path, "w") as z:
            z.writestr("FlyingProbeTesting.json", json.dumps(data))
        return path

    def test_signed_y_repeated_exposed_pad_and_distinct_nc(self):
        summary, links = audit(self.native, self.gerber, self.ipc)
        self.assertEqual(
            (summary["probe_records"], summary["unique_pads"], summary["ipc_vias"]), (91, 79, 58)
        )
        self.assertEqual(len(set(summary["isolated_alias"].values())), 29)
        pads = [
            p
            for c in self.native["components"]
            if c["designator"] == "U1"
            for p in c["pads"]
            if p["number"] == "41"
        ]
        self.assertEqual(len({links["ipc_lines"][p["id"]] for p in pads}), 9)
        self.assertEqual({idx for p in pads for idx in links["probe_rows"][p["id"]]}, set(range(83, 92)))
        self.assertEqual(len(set(links["ipc_lines"].values())), 137)

    def test_flying_probe_loss_duplicate_floating_merge_and_wrong_pose(self):
        for op in (
            lambda d: d["pins"]["rows"].pop(-2),
            lambda d: d["pins"]["rows"].pop(7),
            lambda d: d["pins"]["rows"].__setitem__(-1, d["pins"]["rows"][-2][:]),
            lambda d: d["pins"]["rows"][49].__setitem__(6, "NET_2"),
            lambda d: d["pins"]["rows"][51].__setitem__(6, "GND"),
            lambda d: d["pins"]["rows"][6].__setitem__(3, 900),
            lambda d: d["pins"]["rows"][6].__setitem__(10, 50),
            lambda d: d["components"]["rows"][2].__setitem__(5, 0),
            lambda d: d["pins"]["rows"][7].__setitem__(5, "SMD"),
        ):
            with self.subTest(op=op), self.assertRaises(ValueError):
                audit(self.native, self.change(op), self.ipc)

    def test_ipc_rejects_moved_net_drill_rotation_and_missing_record(self):
        raw = self.ipc.read_text(encoding="utf-8-sig")
        via = next(s for s in raw.splitlines() if s.startswith("317GND") and "VIA" in s)
        for old, new in (
            ("X 008500Y-009000", "X 008500Y 009000"),
            ("X 008500Y-009000", "X 008501Y-009000"),
            ("D0433PA00", "D0434PA00"),
            ("X0555Y0531", "X0555Y0530"),
            ("317OUT_1", "317OUT_3"),
            ("327N/C", "327GND"),
            ("R180 S2", "R090 S2"),
            ("D0120PA00", "D0110PA00"),
            ("X0240Y ", "X0230Y "),
            (via + "\n", ""),
            ("CUST 0", "CUST 1"),
            ("999\n", ""),
        ):
            with self.subTest(fault=old):
                self.assertIn(old, raw)
                ipc = self.root / "wrong.ipc"
                ipc.write_text(raw.replace(old, new, 1), encoding="utf-8")
                with self.assertRaises(ValueError):
                    audit(self.native, self.gerber, ipc)

    def test_old_48_contact_list_and_probe_do_not_belong_to_49(self):
        n, g, i = board("kit")
        old = KIT / "initial/pcb/release"
        with self.assertRaisesRegex(ValueError, "IPC-D-356A pad"):
            audit(n, g, old / "ipc356.ipc")
        with self.assertRaisesRegex(ValueError, "probe mismatch"):
            audit(n, old / "gerber.zip", i)
        path = self.root / "bad.ipc"
        path.write_text(
            i.read_text(encoding="utf-8-sig").replace("X0224Y0544", "X0224Y0768"), encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "IPC-D-356A pad"):
            audit(n, g, path)

    def test_old_firmware_related_to_real_hardware_not_just_binary_metadata(self):
        old = DEMO / "mixed-controller/pcb-test/ready/project"
        for tag, folder, values in (
            ("en", old, [6, 5, 4, 7]),
            ("kit", KIT / "app48/build-proof", [8, 9, 73, 100000]),
        ):
            _m, d, _, image, elf = inputs(tag)
            oldelf = next(folder.rglob("firmware.elf"))
            with self.assertRaisesRegex(ValueError, "Compiled GPIO table"):
                bench.firmware(read_json(d), values, folder / "firmware-merged.bin", oldelf)
            with self.assertRaisesRegex(ValueError, "different ELF"):
                bench.firmware(read_json(d), values, image, oldelf)
            with self.assertRaisesRegex(ValueError, "requires"):
                bench.firmware(read_json(d), values, None, None)
            design = read_json(d)
            next(f for f in design["facts"] if f["id"] == "behavior")["value"] = "different application"
            with self.assertRaisesRegex(ValueError, "behavior"):
                bench.firmware(design, values, image, elf)


def rows(state):
    return {r["id"]: r for r in state["stages"]}


def request(area, revision=14):
    return {
        "base_revision": revision,
        "stage": "bench",
        "areas": [area],
        "configuration": None,
        "note": "测试变更影响",
    }


class BenchWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        for tag in ("kit", "en"):
            arch.prepare(*inputs(tag), cls.root / tag)
        flow = cls.root / "flow"
        runpy.run_path(str(DEMO / "pcb-electrical/workflow.py"))["build"]("kit", flow)
        wb.import_plan(Store(flow), cls.root / "kit", 13)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def copy_flow(self):
        return Store(shutil.copytree(self.root / "flow", self.tmp / "project"))

    def test_checklist_uses_current_order_real_locations_and_actual_harness(self):
        for tag, n, steps in (("en", 137, 12), ("kit", 25, 7)):
            plan = self.root / tag
            r = read_json(plan / "plan.json")
            with (plan / "points.csv").open("r", encoding="utf-8-sig", newline="") as f:
                records = list(csv.DictReader(f))
            self.assertEqual(len(records), n)
            self.assertEqual({p["计划_SHA256"] for p in records}, {r["plan_sha256"]})
            self.assertEqual(len(r["steps"]), steps)
            self.assertTrue(all(x["status"] == "not_run" for x in r["steps"]))
            self.assertEqual(r["physical"], "not_run")
            heads = {p["位置"]: p for p in records if p["位置"].startswith("J")}
            if tag == "en":
                self.assertEqual(
                    [heads[f"J2.{i}"]["GPIO"] for i in range(1, 5)], ["GPIO6", "GPIO5", "GPIO4", "GPIO7"]
                )
                self.assertEqual(heads["J2.3"]["对应端"], "U1.4")
                self.assertEqual(heads["J2.3"]["距板底_mm"], "5.0800")
                self.assertEqual(heads["J3.3"]["GPIO"], "GPIO43")
                self.assertEqual(heads["J3.4"]["对应端"], "U1.36")
                self.assertIn(
                    "GPIO6、GPIO5、GPIO4、GPIO7", (plan / "checklist.md").read_text(encoding="utf-8")
                )
            else:
                self.assertEqual(heads["J1.3"]["对应端"], "DevKit J1.15")
                self.assertEqual(heads["J1.3"]["GPIO"], "GPIO9")
                self.assertIn("0x92 / 0x93", (plan / "checklist.md").read_text(encoding="utf-8"))
            with ZipFile(plan / arch.SNAPSHOT) as z:
                self.assertEqual(len(z.namelist()), 10)
                self.assertFalse(any(f.endswith((".html", ".py", ".js")) for f in z.namelist()))

    def test_hardware_only_uses_nondefault_harness_and_no_binary(self):
        manifest, _, ipc, *_ = inputs("kit")
        design = KIT / "hardware-only-75mm/input.json"
        report = arch.prepare(manifest, design, ipc, None, None, self.tmp / "plan")
        self.assertIsNone(report["firmware"])
        self.assertEqual(report["basis"]["cable_mm"], 75)
        self.assertIn("75 mm", report["steps"][0]["action"])
        self.assertEqual([x["id"] for x in report["steps"]], ["K01", "K02", "K03", "K04"])
        self.assertEqual(read_json(design)["workflow"]["reference_modification"], "unspecified")
        with ZipFile(self.tmp / "plan" / arch.SNAPSHOT) as z:
            self.assertEqual(len(z.namelist()), 8)
        with self.assertRaisesRegex(ValueError, "already exists"):
            arch.prepare(manifest, design, ipc, None, None, self.tmp / "plan")

    def test_current_workflow_binds_measurement_plan_without_upgrading_other_evidence(self):
        store = Store(self.root / "flow")
        old, now = store.view(13), store.view()
        self.assertNotIn("bench", rows(old))
        self.assertEqual(now["state"]["workflow_version"], "0.4")
        self.assertEqual([r for r in now["state"]["stages"] if r["id"] != "bench"], old["state"]["stages"])
        self.assertEqual(rows(now)["bench"]["plan"]["physical"], "not_run")
        self.assertEqual(rows(now)["physical"]["status"], "pending")
        self.assertEqual(rows(now)["user_test"]["status"], "pending")
        self.assertEqual(rows(now)["physical"]["dependencies"], ["manufacturing", "bench"])
        result = wb.check_stored(store)
        self.assertEqual(result["status"], "plan_verified")
        self.assertEqual(result["approvals"], "none")
        with self.assertRaisesRegex(ValueError, "design differs"):
            wb.bind(store.load(), store.root, read_json(self.root / "en/plan.json"))
        with self.assertRaisesRegex(ValueError, "Revision conflict"):
            wb.import_plan(store, self.root / "kit", 13)
        self.assertEqual(store.load()["revision"], 14)

    def test_review_binds_the_ipc_bytes_even_if_contacts_are_identical(self):
        store = self.copy_flow()
        state = store.load()
        self.assertEqual(wb.data(store, 14)["review_ipc"], "matched")
        manifest, design, ipc, image, elf = inputs("kit")
        changed = self.tmp / "changed.ipc"
        changed.write_bytes(ipc.read_bytes().replace(b"C  Time:", b"C  Re-export time:", 1))
        self.assertNotEqual(sha(ipc), sha(changed))
        plan = self.tmp / "replacement"
        replacement = arch.prepare(manifest, design, changed, image, elf, plan)
        original = read_json(self.root / "kit/plan.json")
        self.assertEqual(original["geometry"], replacement["geometry"])
        with self.assertRaisesRegex(ValueError, "IPC differs"):
            wb.bind(state, store.root, replacement)
        stage = rows(state)["manufacturing"]
        proof = next(p for p in stage["evidence"] if p["kind"] == "tool_execution")
        review = read_json(store.root / proof["path"])
        edited = self.tmp / "edited.json"

        def observation():
            write_json(edited, review)
            return {
                "base_revision": 14,
                "stage": "manufacturing",
                "status": "blocked",
                "note": "审核文件变更测试",
                "blockers": stage["blockers"],
                "evidence": [dict(proof, path=edited.name, sha256=sha(edited))],
            }

        item = next(f for f in review["files"] if f["id"] == "ipc")
        review["files"].remove(item)
        with self.assertRaisesRegex(ValueError, "one single-board IPC"):
            store.record(observation(), self.tmp)
        review["files"].append(dict(item, sha256=sha(changed)))
        new = store.record(observation(), self.tmp)
        self.assertEqual(rows(new)["bench"]["status"], "stale")
        self.assertEqual(rows(new)["pcb"]["status"], "completed")
        self.assertIn("bench", new["event"]["affected"])
        with self.assertRaisesRegex(ValueError, "IPC differs"):
            wb.bind(new, store.root, original)
        updated = wb.import_plan(store, plan, 15)
        self.assertEqual(rows(updated)["bench"]["status"], "completed")
        self.assertEqual(wb.data(store, 16)["review_ipc"], "matched")
        self.assertEqual(wb.data(store, 14)["report"], original)
        self.assertEqual(rows(updated)["manufacturing"]["status"], "blocked")

    def test_plan_and_previous_artifacts_are_not_measurements(self):
        store = self.copy_flow()
        state = store.load()
        for item in rows(state)["bench"]["evidence"]:
            with self.assertRaisesRegex(ValueError, "not a physical measurement"):
                store.record(
                    {
                        "base_revision": 14,
                        "stage": "physical",
                        "status": "in_progress",
                        "note": "误用计划测试",
                        "blockers": [],
                        "evidence": [dict(item, kind="physical_measurement")],
                    },
                    store.root,
                )
        self.assertEqual(store.load()["revision"], 14)
        with self.assertRaisesRegex(ValueError, "import-bench"):
            store.record(
                {
                    "base_revision": 14,
                    "stage": "bench",
                    "status": "completed",
                    "note": "不能绕过导入",
                    "blockers": [],
                    "evidence": rows(state)["bench"]["evidence"],
                },
                store.root,
            )

    def test_changes_invalidate_only_affected_plans(self):
        store = self.copy_flow()
        state = store.load()
        for key in ("firmware", "power", "pins", "mechanical"):
            self.assertIn("bench", preview(state, request(key))[1])
        for key in ("models", "electrical", "documentation"):
            self.assertNotIn("bench", preview(state, request(key))[1])
        self.assertEqual(preview(state, request("bench"))[1], ["bench", "physical", "delivery"])
        stale = store.change(request("firmware"))
        self.assertEqual(rows(stale)["bench"]["status"], "stale")
        self.assertNotIn("plan", rows(store.view())["bench"])
        self.assertEqual(rows(stale)["electrical"]["status"], "blocked")
        with self.assertRaisesRegex(ValueError, "No current bench"):
            wb.data(store, 15)
        self.assertTrue(wb.data(store, 14)["historical"])
        with self.assertRaisesRegex(ValueError, "firmware differs"):
            wb.bind(stale, store.root, read_json(self.root / "kit/plan.json"))

    def test_refreshed_hash_cannot_relabel_measurements_or_remove_positions(self):
        store = self.copy_flow()
        state = store.load()
        proof = next(x for x in rows(state)["bench"]["evidence"] if x["path"].endswith(".json"))
        path = store.root / proof["path"]
        original = read_json(path)
        for edit in (
            lambda r: r["geometry"]["points"].pop(),
            lambda r: r["steps"].pop(),
            lambda r: r["steps"][0].update(status="passed"),
            lambda r: r["wiring"]["SDA"].update(gpio=9),
            lambda r: r.update(physical="passed"),
        ):
            r = deepcopy(original)
            edit(r)
            del r["plan_sha256"]
            r["plan_sha256"] = sha256(dump(r)).hexdigest()
            write_json(path, r)
            proof["sha256"] = sha(path)
            state["event"]["plan_sha256"] = r["plan_sha256"]
            with self.assertRaisesRegex(ValueError, "exported positions"):
                validate(state, store.root)

    def test_exports_and_archive_are_rederived_not_trusted(self):
        folder = shutil.copytree(self.root / "kit", self.tmp / "changed")
        for name in ("index.html", "points.csv", "checklist.md"):
            path = folder / name
            path.write_bytes(path.read_bytes()[:-50])
            with self.assertRaisesRegex(ValueError, "Changed or incomplete"):
                arch.verify(folder)
            shutil.copyfile(self.root / "kit" / name, path)
        for omit, reason in (
            (arch.IPC, "Unexpected bench snapshot contents"),
            (arch.ELF, "unexpected bench files"),
        ):
            with (
                ZipFile(self.root / "kit" / arch.SNAPSHOT) as z,
                ZipFile(folder / arch.SNAPSHOT, "w", compression=ZIP_DEFLATED) as out,
            ):
                for name in z.namelist():
                    out.writestr("inputs/missing" if name == omit else name, z.read(name))
            with self.assertRaisesRegex(ValueError, reason):
                arch.verify(folder)

    def test_only_checked_data_and_static_renderer_are_served(self):
        store = self.copy_flow()
        svc = server(store.root, 0)
        t = threading.Thread(target=svc.serve_forever, daemon=True)
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(svc.server_close)
        self.addCleanup(svc.shutdown)

        def get(route):
            client = HTTPConnection("127.0.0.1", svc.server_port, timeout=10)
            try:
                client.request("GET", route)
                r = client.getresponse()
                return r.status, r.read(), dict(r.getheaders())
            finally:
                client.close()

        status, body, headers = get("/bench/14/")
        self.assertEqual(status, 200)
        self.assertIn(b"/bench.js", body)
        self.assertNotIn(b"application/json", body)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("bus-width", json.loads(get("/api/bench/14")[1])["cases"])
        self.assertEqual(get("/bench/14/points.csv")[1], (self.root / "kit/points.csv").read_bytes())
        self.assertEqual(get("/bench/14/index.html")[0], 400)
        store.change(request("mechanical"))
        for path in ("/bench/13/", "/bench/15/", "/api/bench/15", "/bench/15/points.csv"):
            self.assertEqual(get(path)[0], 400)
        self.assertTrue(json.loads(get("/api/bench/14")[1])["historical"])
