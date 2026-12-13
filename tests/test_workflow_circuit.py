"""Engineering records from actual boards; no user, factory or physical observation is fabricated."""

import json
import runpy
import shutil
import tempfile
import threading
import unittest
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from codesign_agent import circuit
from codesign_agent import workflow_circuit as wc
from codesign_agent.production import read_json, sha
from codesign_agent.workflow import Store, dependency_graph, preview, validate
from codesign_agent.workflow_web import server

ROOT = Path(__file__).resolve().parents[1]
DEMO = runpy.run_path(str(ROOT / "examples/behavior/pcb-electrical/workflow.py"))
sources = DEMO["sources"]


def rows(state):
    return {row["id"]: row for row in state["stages"]}


def change(area, revision=13):
    return {
        "base_revision": revision,
        "stage": "electrical",
        "note": "检查工况及边界",
        "areas": [area],
        "configuration": None,
    }


def record(row, revision=13):
    return {
        "base_revision": revision,
        "stage": row["id"],
        **{k: row[k] for k in ("status", "note", "blockers", "evidence")},
    }


class WorkflowCircuit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        for tag in ("kit", "en"):
            DEMO["build"](tag, cls.root / tag)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.store = Store(shutil.copytree(self.root / "en", self.tmp / "project"))

    def test_two_revisions_replay_without_original_directories_or_solver(self):
        for tag, count, hits, agent, user in (
            ("en", 12, 5, "completed", "awaiting_user"),
            ("kit", 10, 4, "blocked", "pending"),
        ):
            store = Store(self.root / tag)
            before, after = store.view(12), store.view()
            self.assertEqual(len(before["stages"]), 11)
            self.assertEqual(before["state"]["workflow_version"], "0.2")
            self.assertNotIn("electrical", before["areas"])
            self.assertEqual(after["state"]["workflow_version"], "0.3")
            self.assertEqual(after["state"]["event"]["kind"], "circuit_import")
            self.assertEqual(len(after["stages"]), 12)
            tests = rows(after)
            self.assertEqual(tests["electrical"]["status"], "blocked")
            self.assertEqual(tests["electrical"]["dependencies"], ["pcb"])
            self.assertEqual(len(tests["electrical"]["blockers"]), hits)
            self.assertEqual(tests["agent_test"]["status"], agent)
            self.assertEqual(tests["user_test"]["status"], user)
            self.assertEqual(tests["manufacturing"]["status"], "blocked")
            self.assertEqual(tests["physical"]["status"], "pending")
            self.assertEqual(
                set(tests["manufacturing"]["dependencies"]), {"pcb", "user_test", "electrical"}
            )
            with patch.object(circuit, "execute", side_effect=AssertionError("unexpected solver")):
                proof = wc.check_stored(store)
            self.assertEqual(proof["cases"], count)
            self.assertEqual(proof["review"], tests["electrical"]["study"]["review"])
            self.assertEqual(proof["decisions"]["user_acceptance"], "pending")
            self.assertEqual(proof["decisions"]["physical"], "not_run")

    def test_change_preview_distinguishes_digital_and_electrical_coverage(self):
        state = self.store.load()
        for area in ("pins", "power", "mechanical"):
            _, affected = preview(state, change(area))
            self.assertTrue(
                {"pcb", "electrical", "agent_test", "user_test", "manufacturing"} <= set(affected)
            )
        for area in ("firmware", "models", "documentation"):
            self.assertNotIn("electrical", preview(state, change(area))[1])
        self.assertEqual(
            preview(state, change("electrical"))[1], ["electrical", "manufacturing", "physical", "delivery"]
        )
        state = self.store.change(change("firmware"))
        self.assertEqual(rows(state)["electrical"]["status"], "blocked")
        self.assertEqual(rows(state)["agent_test"]["status"], "stale")
        self.assertEqual(rows(state)["pcb"]["status"], "completed")

    def test_inapplicable_board_and_scope_do_not_add_work(self):
        state = self.store.load()
        delivery = deepcopy(state["delivery"])
        delivery.update(form="development_board", custom_pcb=False, test_scope="interface_only")
        request = change("requirements")
        request.update(
            stage="solution", configuration={"delivery": delivery, "firmware": state["firmware"]}
        )
        updated = self.store.change(request)
        self.assertNotIn("electrical", dependency_graph(updated))
        self.assertNotIn("electrical", self.store.view()["areas"])
        self.assertEqual(rows(updated)["electrical"]["status"], "not_applicable")
        self.assertEqual(dependency_graph(updated)["physical"], ["user_test"])
        with self.assertRaisesRegex(ValueError, "valid change area"):
            self.store.change(change("electrical", 14))
        with self.assertRaisesRegex(ValueError, "No current"):
            wc.check_stored(self.store)

    def test_replacing_pcb_invalidates_waveforms_and_replacing_agent_does_not(self):
        original = self.store.load()
        new = self.store.record(record(rows(original)["agent_test"]), self.store.root)
        self.assertEqual(new["workflow_version"], "0.3")
        self.assertEqual(rows(new)["electrical"], rows(original)["electrical"])
        changed = self.store.record(record(rows(new)["pcb"], 14), self.store.root)
        self.assertEqual(rows(changed)["electrical"]["status"], "stale")
        self.assertEqual(rows(changed)["agent_test"]["status"], "stale")

    def test_no_generic_completion_or_erasing_review_todos(self):
        state = self.store.load()
        stage = rows(state)["electrical"]
        stage.update(status="completed", blockers=[])
        with self.assertRaisesRegex(ValueError, "import-circuit"):
            self.store.record(record(stage), self.store.root)
        with self.assertRaisesRegex(ValueError, "electrical findings"):
            validate(state, self.store.root)
        self.assertEqual(self.store.load()["revision"], 13)

    def test_wrong_board_design_or_old_revision_never_advances_head(self):
        head = sha(self.store.root / "HEAD.json")
        with self.assertRaisesRegex(ValueError, "design differs"):
            wc.import_circuit(self.store, *sources("kit"), 13)
        with self.assertRaisesRegex(ValueError, "Revision conflict"):
            wc.import_circuit(self.store, *sources("en"), 12)
        report = read_json(sources("en")[2] / "circuit-report.json")
        for field in ("pcb_uuid", "source_files_sha256", "nets", "profile"):
            wrong = deepcopy(report)
            wrong["basis"][field] = None
            with self.assertRaisesRegex(ValueError, "another PCB revision"):
                wc.bind(self.store.load(), self.store.root, wrong)
        self.assertEqual(sha(self.store.root / "HEAD.json"), head)

    def test_reimport_cannot_refresh_invalidated_results(self):
        before = sha(self.store.root / "revisions/000013.json")
        state = self.store.change(change("electrical"))
        self.assertEqual(rows(state)["electrical"]["status"], "stale")
        self.assertEqual(rows(state)["user_test"]["status"], "awaiting_user")
        with self.assertRaisesRegex(ValueError, "new analysis"):
            wc.import_circuit(self.store, *sources("en"), 14)
        with self.assertRaisesRegex(ValueError, "No current"):
            wc.check_stored(self.store)
        self.assertEqual(sha(self.store.root / "revisions/000013.json"), before)
        self.assertEqual(self.store.load()["revision"], 14)

    def test_wrong_run_receipt_or_mismatched_event_never_counts(self):
        state = self.store.load()
        state["event"]["study_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "different study"):
            validate(state, self.store.root)
        prior = self.store.load()
        state = self.store.change(change("documentation"))
        state["event"] = dict(
            prior["event"],
            kind="circuit_run",
            base_revision=13,
            started_at=prior["created_at"],
            solver_sha256="0" * 64,
            same_study_as_previous=True,
        )
        with self.assertRaisesRegex(ValueError, "solver execution"):
            validate(state, self.store.root)
        state["event"]["solver_sha256"] = read_json(sources("en")[2] / "circuit-report.json")["tool"][
            "executable_sha256"
        ]
        state["event"]["same_study_as_previous"] = False
        with self.assertRaisesRegex(ValueError, "comparison"):
            validate(state, self.store.root)

    def test_wrong_design_stops_before_solver_and_leaves_diagnostics(self):
        m, d, _ = sources("kit")
        output = self.tmp / "attempt"
        with (
            patch.object(circuit, "execute", side_effect=AssertionError("solver ran")),
            self.assertRaisesRegex(ValueError, "design differs"),
        ):
            wc.run_circuit(self.store, m, d, "unused", output, 13)
        self.assertTrue((output / "incomplete.json").is_file())
        self.assertEqual(self.store.load()["revision"], 13)

    def test_incomplete_or_corrupt_snapshot_rejected_even_with_new_outer_hash(self):
        state = self.store.load()
        stage = rows(state)["electrical"]
        bundle = wc.identify(stage, self.store.root)[".zip"]
        proof = next(p for p in stage["evidence"] if p["path"].endswith(".zip"))
        scratch = self.tmp / "keep.zip"
        shutil.copyfile(bundle, scratch)
        for omit in ("study/start-slow/curve.dat.gz", "study/circuit-report.json", "inputs/design.json"):
            with ZipFile(scratch) as src, ZipFile(bundle, "w", compression=ZIP_DEFLATED) as dest:
                for name in src.namelist():
                    if name != omit:
                        dest.writestr(name, src.read(name))
            proof["sha256"] = sha(bundle)
            with self.assertRaisesRegex(ValueError, "snapshot|circuit proof"):
                validate(state, self.store.root)
        bundle.write_bytes(b"partial")
        proof["sha256"] = sha(bundle)
        with self.assertRaisesRegex(ValueError, "Damaged or incomplete"):
            validate(state, self.store.root)

    def test_offline_curve_corruption_or_swapped_explanation_rejected(self):
        store = Store(self.root / "kit")
        archive = wc.identify(wc.current(store.load()), store.root)[".zip"]
        changed = self.tmp / "changed.zip"
        with ZipFile(archive) as src, ZipFile(changed, "w", compression=ZIP_DEFLATED) as dest:
            for name in src.namelist():
                dest.writestr(
                    name, b"not a curve" if name.endswith("/bus-leak/curve.dat.gz") else src.read(name)
                )
        with self.assertRaisesRegex(ValueError, "Corrupt waveform"):
            wc.open_study(changed)
        other = wc.identify(wc.current(self.store.load()), self.store.root)[".zip"]
        state = self.store.load()
        proof = next(p for p in rows(state)["electrical"]["evidence"] if p["path"].endswith(".zip"))
        shutil.copyfile(archive, other)
        proof["sha256"] = sha(other)
        with self.assertRaisesRegex(ValueError, "Missing circuit proof|differ"):
            validate(state, self.store.root)

    def test_import_never_takes_neighbor_files_or_incomplete_runs(self):
        manifest, design, study = sources("kit")
        extra = shutil.copytree(study, self.tmp / "study")
        (extra / "private-note.txt").write_text("not a study input")
        out = self.tmp / "test.zip"
        wc.pack(manifest, design, extra, out)
        with ZipFile(out) as z:
            self.assertFalse(any("private-note" in f for f in z.namelist()))
        (extra / "incomplete.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            wc.pack(manifest, design, extra, self.tmp / "incomplete.zip")
        bad = read_json(manifest)
        bad["files"][0]["path"] = "../../other"
        with self.assertRaisesRegex(ValueError, "leaves snapshot"):
            wc.source_names(bad)

    def serve(self):
        svc = server(self.store.root, 0)
        thread = threading.Thread(target=svc.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(svc.server_close)
        self.addCleanup(svc.shutdown)

        def get(path):
            con = HTTPConnection("127.0.0.1", svc.server_port, timeout=10)
            try:
                con.request("GET", path)
                r = con.getresponse()
                return r.status, r.read(), dict(r.getheaders())
            finally:
                con.close()

        return get

    def test_numeric_api_original_bytes_and_historical_only_read_after_change(self):
        get = self.serve()
        code, html, headers = get("/circuit/13/")
        self.assertEqual(code, 200)
        self.assertIn(b"workflow-study.js", html)
        self.assertNotIn(b"const study=", html)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("unsafe-inline", headers["Content-Security-Policy"])
        proof = json.loads(get("/api/circuit/13")[1])
        self.assertEqual(proof["revision"], 13)
        self.assertEqual(sum(len(c["points"]) for c in proof["cases"]), 51241)
        self.assertEqual(proof["key"], self.store.load()["event"]["study_sha256"])
        for f in ("case.cir", "run.log", "curve.dat.gz"):
            code, body, h = get("/circuit/13/start-slow/" + f)
            self.assertEqual(code, 200)
            self.assertNotIn("html", h["Content-Type"])
            self.assertEqual(body, (sources("en")[2] / "start-slow" / f).read_bytes())
        self.store.change(change("electrical"))
        for path in (
            "/api/circuit/12",
            "/api/circuit/14",
            "/circuit/14/",
            "/circuit/14/start-nom/case.cir",
            "/circuit/13/start-slow/index.html",
            "/circuit/13/bus-nom/run.log",
            "/artifact/13/electrical/-1",
        ):
            self.assertEqual(get(path)[0], 400, path)
        self.assertIn("历史快照 v13", get("/circuit/13/")[1].decode())
        self.assertNotIn("study", rows(self.store.view())["electrical"])
        self.assertEqual(self.store.load()["revision"], 14)
