"""Numerics, immutable provenance and version binding. No actual instrument or board."""

import json
import runpy
import shutil
import tempfile
import threading
import unittest
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from codesign_agent import scope
from codesign_agent import scope_archive as archive
from codesign_agent import workflow_bench as wb
from codesign_agent import workflow_scope as ws
from codesign_agent.production import read_json, sha
from codesign_agent.scope_csv import Trace, parse
from codesign_agent.scope_metrics import screen
from codesign_agent.workflow import Store, validate
from codesign_agent.workflow_web import server

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/behavior"
ARCH = ROOT / "artifacts/behavior"
STUDY = ARCH / "2026-12-13-pcb-electrical"
BENCH = ARCH / "2026-12-13-pcb-bench"
LIMITS = {"min_v": 3.2, "max_v": 3.4}


def synthetic(mode, times, voltage, **signals):
    trace = Trace(times, dict(VDD33=voltage, **signals), {})
    return screen(mode, trace, trace.channels, LIMITS)


def bus(pulses, *, extra=None):
    """Trapezoids in ns. Every transition spans 100 ns from rail to rail."""
    import bisect

    def wave(t, edges):
        n = bisect.bisect_right(edges, t)
        if not n:
            return 0
        ramp = min(1, (t - edges[n - 1]) / 100)
        return (ramp if n % 2 else 1 - ramp) * 3.3

    x = list(range(-1000, 32005, 5))
    line = [wave(t, pulses) for t in x]
    other = [wave(t, [200, 6000, 10600, 16400, 21200, 27000]) for t in x]
    if extra:
        extra(line, other)
    return synthetic("bus", [t * 1e-9 for t in x], [3.3] * len(x), SDA=other, SCL=line)


class TraceTests(unittest.TestCase):
    def test_explicit_units_and_negative_pretrigger(self):
        blob = "\ufeffTime,CH1,CH2\r\nµs,mV,V\r\n-1,3200,0\r\n0,3400,3.3e+0\r\n".encode()
        trace = parse(blob)
        self.assertEqual(trace.time, [-1e-6, 0])
        self.assertEqual(trace.channels["CH2"], [0, 3.3])
        self.assertAlmostEqual(trace.channels["CH1"][-1], 3.4)
        self.assertAlmostEqual(parse(b"time_ns,A_V\n0,2\n1e3,1").time[-1], 1e-6)

    def test_reject_ambiguous_units_and_bad_samples(self):
        for header in (
            "time,CH1",
            "time_s,CH1",
            "time_s,CH1_A",
            "time_Hz,CH1_V",
            "time_ns,A_V,a_mV",
            "time_us,TIME_V",
            "time_s,CH1_V,CH1_V",
        ):
            with self.subTest(header=header), self.assertRaises(ValueError):
                parse((header + "\n0,2\n1,3").encode())
        for row in (
            "1,nan",
            "1,4e999",
            "1,1e-400",
            "0.0,2",
            "-1,3",
            "1,2,3",
            "1,",
            "1,2_3",
            "inf,3",
            "1,+Infinity",
            '1,"2',
            '1,"2,1"',
            "1,2000",
        ):
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse(("time_s,A_V\n0,3\n" + row).encode())

    def test_worst_later_cycle_and_threshold_interpolation(self):
        clean = bus([0, 5000, 10000, 15000, 20000, 25000])
        self.assertEqual(clean["screening"], "within_window")
        result = bus([0, 5000, 10000, 15000, 20000, 24000])
        self.assertEqual(result["flags"], ["SCL_HIGH"])
        m = result["metrics"]["SCL"]
        self.assertEqual(m["high_us"]["count"], 3)
        self.assertAlmostEqual(m["high_us"]["value"], 3.96)
        self.assertAlmostEqual(m["high_us"]["from_s"] * 1e9, 20070)
        self.assertAlmostEqual(m["low_us"]["value"], 4.96)
        self.assertAlmostEqual(m["rise_ns"]["value"], 40)
        self.assertAlmostEqual(m["fall_ns"]["value"], 40)

    def test_chatter_short_transitions_weak_low_and_missing_clock(self):
        edges = [0, 5000, 10000, 15000, 20000, 25000]

        def chatter(line, data):
            line[100] = 1.7

        def flicker(line, data):
            line[100] = 3.3

        def weak(line, data):
            for i in range(3100, 4300):
                line[i] = max(0.6, line[i])

        self.assertIn("SCL_RECROSS", bus(edges, extra=chatter)["issues"])
        self.assertIn("SCL_GLITCH", bus(edges, extra=flicker)["issues"])
        self.assertIn("SCL_UNDERRESOLVED", bus(edges, extra=flicker)["issues"])
        self.assertIn("SCL_LEVEL", bus(edges, extra=weak)["flags"])
        self.assertIn("SCL_MISSING_LOW", bus([0, 5000])["issues"])
        self.assertIn("SCL_MISSING_RISE", bus([])["issues"])
        self.assertIn("SCL_TRUNCATED", bus([0, 5000, 31950])["issues"])

    def test_cannot_infer_short_pulses_from_sparse_or_truncated_samples(self):
        t = [i * 1e-6 for i in range(501)]
        signal = [3.3 if i < 100 or 220 <= i < 300 or i >= 330 else 0 for i in range(501)]
        result = synthetic("reset", t, [3.3] * len(t), EN=signal)
        self.assertIn("RESET_LOW_WINDOW", result["flags"])
        self.assertAlmostEqual(result["metrics"]["EN"]["low_us"]["value"], 29.5)
        self.assertEqual(result["metrics"]["EN"]["pulses"], 2)
        self.assertIn("EN_TRUNCATED", synthetic("reset", t[:321], [3.3] * 321, EN=signal[:321])["issues"])
        result = synthetic("reset", t[::10], [3.3] * len(t[::10]), EN=signal[::10])
        self.assertIn("SAMPLE_GAP", result["issues"])

    def test_rail_reference_excursions_must_not_look_normal(self):
        t = [i * 1e-8 for i in range(501)]
        rail = [3.3] * len(t)
        rail[300] = 3.41
        rail[41] = 3.19
        result = synthetic("rail", t, rail)
        m = result["metrics"]["VDD33"]
        self.assertEqual(result["flags"], ["VDD_HIGH", "VDD_LOW"])
        self.assertAlmostEqual(m["drop_from_first_mv"], 110)
        self.assertAlmostEqual(m["peak_to_peak_mv"], 220)
        self.assertEqual(m["min_at_s"], t[41])
        rail[100] = 0
        self.assertIn("INVALID_REFERENCE", synthetic("bus", t, rail, SDA=rail, SCL=rail)["issues"])
        self.assertIn("SHORT_RAIL_WINDOW", synthetic("rail", t[:99], rail[:99])["issues"])

    def test_startup_cannot_hide_overshoot_or_early_release_before_stable(self):
        time = [k * 1e-6 for k in range(600)]
        supply = [0 if k < 10 else 3.3 for k in range(600)]
        signal = [min(3.3, max(0, (k - 150) * 0.016)) for k in range(600)]
        trace = Trace(time, {"VDD33": supply, "EN": signal}, {})
        for series, value, flag in (
            (supply, 4.1, "VDD_BEFORE_STABLE"),
            (supply, -0.5, "VDD_BEFORE_STABLE"),
            (signal, -0.5, "EN_EXCURSION"),
            (signal, 3.2, "EN_BEFORE_STABLE"),
        ):
            with self.subTest(value=value):
                original = series[30]
                series[30] = value
                result = screen("start", trace, trace.channels, LIMITS, 70e-6)
                series[30] = original
                self.assertIn(flag, result["flags"])
                self.assertEqual(result["screening"], "review")

    def test_unresolved_en_edges_are_insufficient_even_if_apparent_width_passes(self):
        times = [k * 1e-6 for k in range(600)]
        supply = [3.3] * len(times)
        signal = [0 if 110 <= k < 250 else 3.3 for k in range(600)]
        result = synthetic("reset", times, supply, EN=signal)
        self.assertGreater(result["metrics"]["EN"]["low_us"]["value"], 50)
        self.assertIn("EN_UNDERRESOLVED", result["issues"])
        self.assertEqual(result["screening"], "insufficient")

    def test_supply_tracking_and_explicit_start_instant(self):
        time = [k * 1e-6 for k in range(500)]
        rail = [3.2 if k >= 10 else 0 for k in range(500)]
        signal = [min(3.2, max(0, (k - 50) * 0.016)) for k in range(500)]
        trace = Trace(time, {"VDD33": rail, "EN": signal}, {})
        result = screen("start", trace, trace.channels, LIMITS, 10.5e-6)
        self.assertAlmostEqual(result["metrics"]["EN"]["guaranteed_low_us"], 89.5)
        self.assertEqual(result["screening"], "within_window")
        for t in (0, -1, 0.1):
            with self.assertRaises(ValueError):
                screen("start", trace, trace.channels, LIMITS, t)
        rail[151] = 3.1
        self.assertIn("VDD_LOW", screen("start", trace, trace.channels, LIMITS, 10.5e-6)["flags"])
        rail[:] = [3.3] * 500
        self.assertIn("START_MISSING", screen("start", trace, trace.channels, LIMITS, 10.5e-6)["issues"])
        signal[:] = [0] * 500
        self.assertIn("EN_HIGH_MISSING", screen("start", trace, trace.channels, LIMITS, 10.5e-6)["issues"])


def fixture(*, scope_input=False, value=3.31):
    # Synthetic test doubles for the parser. Never imported into a delivered project.
    meta = {
        "mode": "rail",
        "source": "fixture",
        "step": "K03",
        "ground": "J1.4",
        "stable_s": None,
        "stable_basis": None,
        "conditions": "synthetic",
        "channels": {"CH1": {"net": "VDD33", "pin": "C1.1"}},
        "origin": {},
    }
    files = {
        "trace.csv": (
            "time_ns,CH1_V\n" + "\n".join(f"{i * 10},{value if i == 150 else 3.3}" for i in range(300))
        ).encode()
    }
    if scope_input:
        meta.update(
            source="scope",
            origin={
                "serial": "TEST-ONLY-1",
                "operator": "unittest",
                "instrument": "dummy",
                "probe": "dummy",
                "calibration": "dummy",
                "captured_at": "2001-01-01T10:00:00+08:00",
                "running_image": "unknown",
            },
        )
        files["wiring.txt"] = b"TEST-ONLY-1 dummy CH1 C1.1 reference J1.4"
    return meta, files


class Captures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.plans = {k: read_json(BENCH / k / "plan.json") for k in ("kit", "en", "hwonly")}
        cls.kit = cls.plans["kit"]
        cls.bus = cls.root / "bus"
        cls.result = archive.replay(cls.kit, STUDY / "kit", "bus-width", cls.bus)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def test_real_archived_solver_curves_unknown_driver_schedule(self):
        report = archive.verify(self.kit, self.bus)
        self.assertEqual(self.result, report)
        self.assertEqual(report["flags"], ["SCL_HIGH"])
        m = report["metrics"]["SCL"]
        self.assertAlmostEqual(m["high_us"]["value"], 3.958216866, places=7)
        self.assertAlmostEqual(m["rise_ns"]["value"], 754.238333, places=4)
        self.assertEqual(m["rise_ns"]["count"], 2)
        self.assertEqual(report["sites"]["signals"]["SCL"]["label"], "J1.3")
        self.assertEqual(report["physical_acceptance"], "pending")
        self.assertEqual(report["observation"], "reference_only")

    def test_gate_independent_reset_start_and_restart(self):
        plan = self.plans["en"]

        def replay(k):
            return archive.replay(plan, STUDY / "en", k, self.tmp / k)

        self.assertAlmostEqual(
            replay("start-nom")["metrics"]["EN"]["guaranteed_low_us"], 2380.98885, places=4
        )
        self.assertIn("EN_LOW_WINDOW", replay("start-slow")["flags"])
        self.assertIn("OFF_RAIL_CLAMP_UNKNOWN", replay("restart-long")["flags"])
        self.assertIn("RESET_LOW_WINDOW", replay("reset-short")["flags"])
        self.assertAlmostEqual(replay("reset-long")["metrics"]["EN"]["low_us"]["value"], 3867.972, places=3)

    def test_wrong_ground_net_plan_board_or_incomplete_capture(self):
        meta, files = fixture()
        for change in (
            {"ground": "J1.2"},
            {"step": "P03"},
            {"mode": "start"},
            {"channels": {"CH1": {"net": "VDD33", "pin": "C1.2"}}},
            {"channels": {"CH1": {"net": "VDD33", "pin": "U1.7"}}},
            {"mode": "bus", "step": "K04", "channels": {"CH1": {"net": "VDD33", "pin": "J1.1"}}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                scope.analyze(self.kit, dict(meta, **change), files)
        for tag in ("hwonly", "en"):
            with self.assertRaisesRegex(ValueError, "another PCB"):
                archive.verify(self.plans[tag], self.bus)
            with self.assertRaisesRegex(ValueError, "Study does not match"):
                archive.replay(self.plans[tag], STUDY / "kit", "bus-nom", self.tmp / "wrong")
        self.assertIsNone(scope.analyze(self.plans["hwonly"], meta, files)["board"]["merged_sha256"])

    def test_instrument_metadata_cannot_confer_signoff(self):
        meta, files = fixture(scope_input=True)
        for field in scope.INSTRUMENT:
            invalid = deepcopy(meta)
            del invalid["origin"][field]
            with self.assertRaises(ValueError):
                scope.analyze(self.kit, invalid, files)
        for wiring in (
            b"",
            b"TEST-ONLY-1 CH1 C1.1",
            b"TEST-ONLY-10 CH1 C1.1 J1.4",
            b"TEST-ONLY-1 CH1 C1.10 J1.4",
            b"TEST-ONLY-1 CH10 C1.1 J1.4",
            b"TEST-ONLY-1 CH1 C1.1 J1.40",
            files["trace.csv"],
        ):
            with self.assertRaises(ValueError):
                scope.analyze(self.kit, meta, {**files, "wiring.txt": wiring})
        for update in ({"running_image": "f" * 64}, {"captured_at": "2026-12-13T21:00:00"}):
            with self.assertRaises(ValueError):
                scope.analyze(self.kit, dict(meta, origin=dict(meta["origin"], **update)), files)
        out = archive.save(self.kit, meta, files, self.tmp / "fixture")
        self.assertIn("IMAGE_UNCONFIRMED", out["issues"])
        self.assertEqual(out["screening"], "insufficient")
        self.assertEqual(out["observation"], "instrument_declaration_unverified")
        self.assertEqual(out["physical_acceptance"], "pending")
        self.assertEqual(out, archive.verify(self.kit, self.tmp / "fixture"))
        with self.assertRaisesRegex(ValueError, "new capture folder"):
            archive.save(self.kit, meta, files, self.tmp / "fixture")

    def test_edited_report_csv_and_archive_entries_are_rejected(self):
        contents = archive.contents(self.bus / archive.NAME)
        changed = deepcopy(self.result)
        changed.update(screening="within_window", flags=[], physical_acceptance="accepted")
        for patch in (
            {"scope.json": archive.encoded(changed)},
            {"trace.csv": contents["trace.csv"] + b"\n"},
            {"extra.txt": b"extra"},
            {"curve.dat.gz": b"wrong"},
        ):
            with self.subTest(f=list(patch)), self.assertRaises(ValueError):
                p = self.tmp / "test.zip"
                with ZipFile(p, "w", compression=ZIP_DEFLATED) as z:
                    for k, v in {**contents, **patch}.items():
                        z.writestr(k, v)
                archive.verify_bundle(self.kit, p)
        target = shutil.copytree(self.bus, self.tmp / "copy")
        (target / "trace.csv").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Changed external"):
            archive.verify(self.kit, target)


def change(area, revision):
    return {
        "base_revision": revision,
        "stage": "bench",
        "areas": [area],
        "configuration": None,
        "note": "复测输入变更",
    }


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.plan = read_json(BENCH / "kit/plan.json")
        cls.bus = cls.root / "bus"
        cls.result = archive.replay(cls.plan, STUDY / "kit", "bus-width", cls.bus)
        cls.flow = cls.root / "flow"
        runpy.run_path(str(DEMO / "pcb-electrical/workflow.py"))["build"]("kit", cls.flow)
        store = Store(cls.flow)
        wb.import_plan(store, BENCH / "kit", 13)
        ws.import_captures(store, [cls.bus], 14)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.store = Store(shutil.copytree(self.flow, self.tmp / "project"))

    def test_batch_is_atomic_and_history_not_backfilled(self):
        old, current = self.store.load(14), self.store.load()
        self.assertEqual(current["workflow_version"], "0.5")
        self.assertEqual(old["stages"], current["stages"])
        self.assertNotIn("captures", old)
        self.assertEqual(ws.check_stored(self.store)["counts"]["instrument"], 0)
        with self.assertRaisesRegex(ValueError, "Revision conflict"):
            ws.import_captures(self.store, [self.bus], 14)
        archive.save(self.plan, *fixture(), self.tmp / "rail")
        with self.assertRaisesRegex(ValueError, "re-labelled"):
            ws.import_captures(self.store, [self.tmp / "rail", self.bus], 15)
        self.assertEqual(self.store.load(), current)
        bad = deepcopy(current)
        bad["captures"][0]["screening"] = "within_window"
        with self.assertRaises(ValueError):
            validate(bad, self.store.root)

    def test_changed_plan_does_not_resurrect_old_samples_after_reimport(self):
        self.store.change(change("bench", 15))
        self.assertFalse(ws.rows_for(self.store.load(), self.store.root))
        restored = wb.import_plan(self.store, BENCH / "kit", 16)
        self.assertFalse(ws.rows_for(restored, self.store.root))
        self.assertEqual(ws.check_stored(self.store, 15)["counts"]["reference"], 1)
        with self.assertRaisesRegex(ValueError, "No current capture"):
            ws.check_stored(self.store)
        with self.assertRaisesRegex(ValueError, "re-labelled"):
            ws.import_captures(self.store, [self.bus], 17)

    def test_firmware_edit_expires_bench_but_not_its_historical_waveforms(self):
        self.store.change(change("firmware", 15))
        self.assertEqual(ws.rows_for(self.store.load(), self.store.root), [])
        self.assertEqual(ws.check_stored(self.store, 15)["counts"]["total"], 1)
        with self.assertRaisesRegex(ValueError, "No current bench"):
            ws.import_captures(self.store, [self.bus], 16)

    def test_instrument_retest_preserves_failures_and_never_approves(self):
        for i, v in enumerate((3.11, 3.32)):
            meta, files = fixture(scope_input=True, value=v)
            meta["origin"]["running_image"] = self.plan["firmware"]["merged_sha256"]
            meta["origin"]["captured_at"] = f"2001-01-01T10:0{i}:00+08:00"
            archive.save(self.plan, meta, files, self.tmp / str(i))
            ws.import_captures(self.store, [self.tmp / str(i)], 15 + i)
        prior = self.store.load()
        self.assertEqual(next(s["status"] for s in prior["stages"] if s["id"] == "physical"), "pending")
        state = self.store.change(change("electrical", 17))
        current = ws.rows_for(state, self.store.root)
        self.assertEqual([x["screening"] for x in current], ["review", "within_window"])
        self.assertEqual(len(state["captures"]), 3)
        self.assertEqual(next(s["status"] for s in state["stages"] if s["id"] == "physical"), "stale")
        self.assertEqual(ws.check_stored(self.store, 17)["counts"]["reference"], 1)
        self.assertEqual(ws.check_stored(self.store)["counts"]["reference"], 0)

    def test_equal_simulation_samples_only_after_another_recorded_run(self):
        # Exercise the version protocol with a stub solver and real reviewed
        # input bytes. No external process, measurement or approval here.
        from unittest.mock import patch

        from codesign_agent import workflow_circuit as wc

        m, d, study = runpy.run_path(str(DEMO / "pcb-electrical/workflow.py"))["sources"]("kit")
        original = self.store.load()
        with patch.object(wc.circuit, "run", return_value=read_json(study / "circuit-report.json")):
            rerun = wc.run_circuit(self.store, m, d, "stub", study, 15)
        self.assertTrue(rerun["event"]["same_study_as_previous"])
        self.assertFalse(ws.rows_for(rerun, self.store.root))
        saved = ws.import_captures(self.store, [self.bus], 16)
        self.assertEqual(len(saved["captures"]), 2)
        self.assertEqual(ws.check_stored(self.store)["superseded"], 1)
        self.assertEqual(ws.check_stored(self.store)["counts"]["instrument"], 0)
        self.assertEqual(saved["captures"][0], original["captures"][0])
        with self.assertRaisesRegex(ValueError, "re-labelled"):
            ws.import_captures(self.store, [self.bus], 17)
        self.store.change(change("documentation", 17))
        self.assertEqual(ws.check_stored(self.store)["counts"]["total"], 1)
        path = self.store.root / "revisions/000016.json"
        rerun["event"]["kind"] = "circuit_import"
        path.write_text(json.dumps(rerun), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "re-labelled"):
            self.store.load()

    def test_existing_samples_cannot_be_renamed_or_pass_for_signoff(self):
        for name in ("capture.zip", "scope.json", "trace.csv"):
            path = self.bus / name
            proof = {
                "path": name,
                "kind": "physical_measurement",
                "description": "test",
                "sha256": sha(path),
            }
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "not a physical"):
                self.store.record(
                    {
                        "stage": "physical",
                        "base_revision": 15,
                        "status": "in_progress",
                        "note": "test",
                        "evidence": [proof],
                        "blockers": [],
                    },
                    self.bus,
                )
        csv = (self.bus / "trace.csv").read_bytes()
        meta, files = fixture(scope_input=True)
        meta.update(
            step="K04",
            mode="bus",
            channels={
                net: {"pin": f"J1.{i}", "net": net} for i, net in enumerate(["VDD33", "SDA", "SCL"], 1)
            },
        )
        files["trace.csv"] = csv.replace(b"SIM", b"")
        files["wiring.txt"] = b"TEST-ONLY-1 J1.4\nVDD33 J1.1\nSCL J1.2\nSDA J1.3"
        with self.assertRaisesRegex(ValueError, "actual pad"):
            scope.analyze(self.plan, meta, files)
        files["wiring.txt"] = b"TEST-ONLY-1 J1.4\nVDD33 J1.1\nSDA J1.2\nSCL J1.3"
        archive.save(self.plan, meta, files, self.tmp / "copy")
        with self.assertRaisesRegex(ValueError, "re-labelled"):
            ws.import_captures(self.store, [self.tmp / "copy"], 15)
        self.assertEqual(self.store.load()["revision"], 15)

    def test_changed_evidence_does_not_pass_on_reload(self):
        row = self.store.load()["captures"][0]
        path = ws.checked_path(self.store.root, row)
        path.write_bytes(path.read_bytes() + b"\x00")
        with self.assertRaisesRegex(ValueError, "Changed or missing scope bundle"):
            self.store.load()

    def test_http_only_current_waveforms_and_bound_raw_files(self):
        srv = server(self.store.root, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        def get(path):
            conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
            try:
                conn.request("GET", path)
                reply = conn.getresponse()
                return reply.status, reply.read(), reply.headers
            finally:
                conn.close()

        key = self.result["capture_sha256"]
        self.assertIn(b"/scope.js", get("/scope/15/")[1])
        self.assertEqual(json.loads(get("/api/scope/15")[1])["totals"]["reference"], 1)
        payload = json.loads(get("/api/scope/15/" + key)[1])
        self.assertEqual(len(payload["signals"]["SCL"]), 4373)
        self.assertEqual(payload["report"], self.result)
        for name in ("scope.json", "trace.csv", "capture.zip"):
            status, raw, headers = get(f"/scope/15/{key}/{name}")
            self.assertEqual(status, 200)
            self.assertEqual(raw, (self.bus / name).read_bytes())
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        for path in ("/scope/14/", "/api/scope/14", "/api/scope/15/bad", f"/scope/15/{key}/curve.dat.gz"):
            self.assertEqual(get(path)[0], 400)
        self.store.change(change("firmware", 15))
        self.assertTrue(json.loads(get("/api/scope/15")[1])["history"])
        self.assertEqual(get("/api/scope/16/" + key)[0], 400)
