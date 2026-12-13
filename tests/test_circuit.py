"""Prevent local RC screens from laundering stale PCB exports or incomplete solver runs."""

import gzip
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from codesign_agent import circuit, circuit_basis
from codesign_agent.native_revision import reviewed_controller_plan
from codesign_agent.planner import build_plan
from codesign_agent.production import read_json, sha, write_json
from codesign_agent.transients import crosscheck, studies

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "artifacts/behavior/2026-12-13-pcb-electrical"
E = ROOT / "examples/behavior"
N = E / "native-revision/ready/project"
K = E / "devkit-temperature/ready/project"
MANIFEST = K / "hardware/pcb-test-manifest.json"
SHEET = K / "design.json"
EXPORTED = K / "hardware/pcb/release/netlist.enet"
KIT = read_json(A / "kit/circuit-report.json")
BOARD = read_json(A / "en/circuit-report.json")


def cases(report):
    return {c["id"]: c for c in report["cases"]}


def scenario(report, key):
    return next(c for c in studies(report["basis"]) if c.key == key)


class InputChecks(unittest.TestCase):
    def test_silently_refreshed_tolerance_fails_before_software_runs(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            netlist = read_json(EXPORTED)
            props = next(
                c["props"] for c in netlist["components"].values() if c["props"]["Designator"] == "R2"
            )
            props["Tolerance"] = "±5%"
            write_json(folder / "netlist.enet", netlist)
            m = read_json(MANIFEST)
            for item in m["files"]:
                p = (
                    folder / "netlist.enet"
                    if item["role"] == "pcb_netlist"
                    else MANIFEST.parent / item["path"]
                )
                item.update(path=str(p), sha256=sha(p))
            write_json(folder / "new.json", m)
            with (
                patch.object(circuit, "execute", side_effect=AssertionError("solver ran")),
                self.assertRaisesRegex(ValueError, "tolerance"),
            ):
                circuit.run(folder / "new.json", SHEET, Path("unused"), folder / "out")
            self.assertTrue((folder / "out/incomplete.json").exists())
            self.assertFalse((folder / "out/circuit-report.json").exists())

    def test_prior_pin_assignment_and_prior_address_are_not_this_revision(self):
        for spec, net, planner in (
            (E / "mixed-controller/design.json", N / "netlist.enet", reviewed_controller_plan),
            (E / "devkit-temperature/initial.json", EXPORTED, build_plan),
        ):
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "networks"):
                circuit_basis.population(read_json(net), planner(read_json(spec)))

    def test_changed_mpn_dielectric_or_c_number_rejected(self):
        pl = reviewed_controller_plan(read_json(N / "design.json"))
        for key, bad in (
            ("Temperature Coefficient", "X7R"),
            ("Manufacturer Part", "similar"),
            ("Supplier Part", "C15850"),
        ):
            data = read_json(N / "netlist.enet")
            props = next(
                c["props"] for c in data["components"].values() if c["props"]["Designator"] == "C3"
            )
            props[key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                circuit_basis.population(data, pl)

    def test_no_firmware_requirement_for_board_analysis(self):
        data = read_json(SHEET)
        data["project"]["mode"] = "hardware_only"
        data["firmware"] = None
        data["workflow"]["generate_firmware"] = False
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            write_json(folder / "hardware.json", data)
            b = circuit_basis.inputs(MANIFEST, folder / "hardware.json", folder / "pcb")
            self.assertEqual(b["source_files_sha256"], KIT["basis"]["source_files_sha256"])
            self.assertNotEqual(b["design_sha256"], KIT["basis"]["design_sha256"])

    def test_stale_board_does_not_run_on_old_or_foreign_profile(self):
        with tempfile.TemporaryDirectory() as td, self.assertRaisesRegex(ValueError, "profiles"):
            circuit_basis.inputs(MANIFEST, N / "design.json", Path(td) / "test")

    def test_output_is_new_and_does_not_overwrite_prior_records(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td)
            (output / "x").write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                circuit.run(MANIFEST, SHEET, None, output)
            self.assertEqual([q.name for q in output.iterdir()], ["x"])


class SolverChecks(unittest.TestCase):
    def test_real_ngspice_error_returned_success_but_no_vector(self):
        rc = A / "calibration"
        self.assertEqual(read_json(rc / "results.json")["bad"]["exit_code"], 0)
        with self.assertRaisesRegex(ValueError, "reported a problem"):
            circuit.validate_log(
                scenario(BOARD, "start-nom"), circuit.read_log(rc / "bad-run.log"), 2013, "47"
            )

    def test_calibration_against_independent_rc_step(self):
        data = gzip.decompress((A / "calibration/rc-curve.dat.gz").read_bytes()).splitlines()
        rows = [tuple(map(float, x.split())) for x in data[1:]]
        self.assertEqual(len(rows), 2013)
        self.assertLess(max(abs(en - v * (1 - math.exp(-t / 0.01))) for t, v, en in rows), 1e-6)

    def test_timeout_keeps_diagnostics(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch(
                "codesign_agent.circuit.subprocess.run",
                side_effect=subprocess.TimeoutExpired("solver", 20, output=b"last output"),
            ),
        ):
            with self.assertRaisesRegex(ValueError, "timed out"):
                circuit.execute(Path("unused"), [], Path(td), "partial.log")
            self.assertEqual((Path(td) / "partial.log").read_bytes(), b"last output")

    def test_solver_cannot_drop_trace_or_insert_nonfinite_result(self):
        c = scenario(KIT, "bus-width")
        raw = gzip.decompress((A / "kit/bus-width/curve.dat.gz").read_bytes()).splitlines()

        def replace(i, field, token):
            row = raw[i].split()
            row[field] = token
            return [*raw[:i], b" ".join(row), *raw[i + 1 :]]

        for damaged in (
            raw[1:],
            raw[:-1],
            raw[:400] + raw[405:],
            raw[:20] + raw[19:],
            replace(23, 1, b"NaN"),
            replace(24, 2, b"-inf"),
            replace(1, 0, b"-0.1"),
            replace(0, 1, b"v(en)"),
        ):
            with self.assertRaises(ValueError):
                circuit.parse_curve(c, b"\n".join(damaged))

    def test_one_wrong_voltage_rejected_even_when_rows_and_times_match(self):
        c = scenario(KIT, "bus-heavy")
        rows = circuit.parse_curve(c, gzip.decompress((A / "kit/bus-heavy/curve.dat.gz").read_bytes()))
        t, v, sda, scl = rows[400]
        rows[400] = (t, v, sda + 0.01, scl)
        with self.assertRaisesRegex(ValueError, "Closed-form"):
            crosscheck(c, rows)

    def test_damaged_and_relabelled_batch_logs(self):
        c = scenario(BOARD, "start-slow")
        log = circuit.read_log(A / "en/start-slow/run.log")
        for a, b in (
            ("start-slow", "start-nom"),
            ("25.0", "55.0"),
            ("8220", "8120"),
            ("done", "aborted"),
            ("done", ""),
        ):
            with self.assertRaises(ValueError):
                circuit.validate_log(c, log.replace(a, b), 8220, "47")


class EvidenceChecks(unittest.TestCase):
    def test_scl_high_can_fail_before_edge_rate_limit(self):
        rows = cases(KIT)
        self.assertAlmostEqual(
            rows["bus-high-r"]["metrics"]["scl"]["rise_ns"],
            KIT["basis"]["i2c"]["budget"]["rise_30_70_ns"],
            delta=0.02,
        )
        self.assertGreater(rows["bus-leak"]["metrics"]["scl"]["high_us"], 4)
        width = rows["bus-width"]
        self.assertEqual(width["flags"], ["SCL_WIDTH"])
        self.assertLess(width["metrics"]["scl"]["high_us"], 4)
        self.assertLess(width["metrics"]["scl"]["rise_ns"], 1000)
        self.assertIn("SDA_RISE", rows["bus-heavy"]["flags"])
        self.assertIn("SCL_FALL", rows["bus-weak"]["flags"])

    def test_en_uses_low_window_not_just_release_crossing(self):
        rows = cases(BOARD)
        self.assertGreater(rows["start-nom"]["metrics"]["guaranteed_low_us"], 2300)
        self.assertEqual(rows["start-slow"]["metrics"]["guaranteed_low_us"], 0)
        self.assertTrue(rows["start-slow"]["metrics"]["high_at_stable"])
        self.assertIn("RESET_LOW_WINDOW", rows["reset-short"]["flags"])
        self.assertIn("OFF_RAIL_CLAMP_UNKNOWN", rows["restart-long"]["flags"])
        self.assertGreater(rows["reset-long"]["metrics"]["guaranteed_low_us"], 1000)

    def test_rail_budget_is_separate_from_device_minimum(self):
        self.assertEqual(cases(KIT)["rail-weak"]["flags"], ["RAIL_BUDGET"])
        self.assertIn("DEVICE_SUPPLY", cases(BOARD)["rail-weak"]["flags"])
        self.assertLess(
            cases(BOARD)["rail-derated"]["metrics"]["rail_at_1us_v"],
            cases(BOARD)["rail-nom"]["metrics"]["rail_at_1us_v"],
        )

    def test_missing_case_changed_deck_or_damaged_waveform_blocks_replay(self):
        c = scenario(KIT, "bus-weak")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "case"
            for name in ("run.log", "case.cir", "curve.dat.gz"):
                shutil.copytree(A / "kit/bus-weak", out, dirs_exist_ok=True)
                if name == "run.log":
                    (out / name).unlink()
                else:
                    (out / name).write_bytes(b"unexpected")
                with self.subTest(name=name), self.assertRaises((ValueError, OSError)):
                    circuit.analyze(c, out, "47", None)

    def test_replay_recomputes_metrics_and_never_grants_approval(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(circuit, "execute", side_effect=AssertionError("not offline")),
        ):
            out = Path(td) / "copy"
            shutil.copytree(A / "kit", out)
            report = read_json(out / "circuit-report.json")
            report["decisions"]["user_acceptance"] = "passed"
            report["cases"][4]["metrics"]["scl"]["high_us"] = 5
            report["review"].clear()
            write_json(out / "circuit-report.json", report)
            with self.assertRaisesRegex(ValueError, "electrical result"):
                circuit.evidence(KIT["basis"], out)

    def test_changed_summary_or_linked_board_view_cannot_be_substituted(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "study"
            shutil.copytree(A / "kit", out)
            (out / "index.html").write_bytes(b"passed")
            with self.assertRaisesRegex(ValueError, "summary"):
                circuit.evidence(KIT["basis"], out)
            (out / "pcb/target-pcb.svg").write_bytes(b"wrong board")
            with self.assertRaisesRegex(ValueError, "PCB view"):
                circuit.verify(MANIFEST, SHEET, out)

    def test_real_archives_replay_both_copper_and_solver_outputs(self):
        for project, manifest, board, expected in [
            (K, MANIFEST, "kit", 4),
            (N, N / "board-test/pcb-test-manifest.json", "en", 5),
        ]:
            report = circuit.verify(manifest, project / "design.json", A / board)
            self.assertEqual(len(report["review"]), expected)
            self.assertEqual(report["status"], "review_required")
            self.assertEqual(report["decisions"]["user_acceptance"], "pending")
            self.assertEqual(report["decisions"]["physical"], "not_run")
            self.assertFalse(any(c["flags"] for c in report["cases"] if c["group"] == "screen"))
