"""Exercise fresh target records and revisions without creating engineering approvals."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import unittest

from codesign_agent.production import read_json, sha, write_json
from codesign_agent.simulation import inspect, observe
from codesign_agent.workflow import configuration, dependency_graph, import_simulation, preview, Store

ROOT = Path(__file__).resolve().parents[1]
READY = ROOT / "examples/behavior/mixed-controller/pcb-test/ready"
PREPARE = importlib.util.spec_from_file_location("mixed_flow", ROOT / "examples/workflow-project/prepare_mixed.py")
MIXED = importlib.util.module_from_spec(PREPARE)
PREPARE.loader.exec_module(MIXED)


def stages(state):
    return {s["id"]: s for s in state["stages"]}


def proof(p, kind):
    return dict(path=str(p), kind=kind, description="Transient unit test", sha256=sha(p))


class TargetWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / "project")
        MIXED.make(self.store.root)
        self.state = self.store.load()
        self.session = read_json(READY / "session.json")

    def change(self, area):
        return dict(base_revision=1, stage="solution", areas=[area], note="Unit test", configuration=None)

    def test_scenario_or_uart_omission_cannot_create_an_easier_target(self):
        for key in ("manual", "timeout", "vectors", "target_pcb", "uart_tx_gpio", "uart_rx_gpio"):
            with self.subTest(key=key):
                c = deepcopy(self.session["candidate"])
                c["scenarios"] = [s for s in c["scenarios"] if s["id"] != key]
                c["auxiliary_mappings"] = [s for s in c["auxiliary_mappings"] if s["gpio_fact"] != key]
                with self.assertRaisesRegex(ValueError, "Missing required scenarios|UART mapping"):
                    inspect(c, READY)
        c = deepcopy(self.session["candidate"])
        c["target"]["eda_pin_names"]["GPIO43"] = "IO17"
        with self.assertRaisesRegex(ValueError, "UART mapping"):
            inspect(c, READY)

    def test_no_feedback_or_interface_demo_cannot_approve_pcb(self):
        with self.assertRaisesRegex(ValueError, "No actual user"):
            import_simulation(self.store, READY / "session.json", "user", 1)
        with self.assertRaisesRegex(ValueError, "scope differs"):
            import_simulation(self.store, READY.parents[1] / "simulation/ready/session.json", "agent", 1)
        self.assertEqual(self.store.load()["revision"], 1)

    def feedback(self, result="passed"):
        log = self.root / "test-only.txt"
        log.write_text("Synthetic unit test; no user or board involved", encoding="utf-8")
        obs = dict(actor="user", source_kind="actual_user_feedback", candidate_sha256=self.session["candidate_sha256"],
                   participant="SYNTHETIC", observed_at="2026-12-13T00:00:00+08:00", note="SYNTHETIC TEST ONLY",
                   results={s["id"]: result for s in self.session["candidate"]["scenarios"]},
                   evidence=[dict(path=log.name, sha256=sha(log), description="Synthetic unit test")])
        observed = self.root / "feedback"
        observe(self.session, READY, obs, self.root, observed)
        return import_simulation(self.store, observed / "session.json", "user", 1)

    def test_digital_feedback_keeps_physical_gaps_and_manufacturing_blocked(self):
        state = self.feedback()
        self.assertEqual(stages(state)["user_test"]["status"], "completed")
        self.assertEqual(stages(self.store.load(1))["user_test"]["status"], "awaiting_user")
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.store.record(dict(stage="manufacturing", base_revision=2, status="completed", blockers=[],
                              note="SYNTHETIC", evidence=[proof(self.root / "test-only.txt", "factory_reply")]), self.root)
        updated = self.store.change(dict(self.change("firmware"), base_revision=2))
        self.assertEqual(stages(updated)["user_test"]["status"], "stale")
        self.assertEqual(stages(updated)["pcb"]["status"], "completed")

    def test_negative_feedback_is_recorded_as_blocked(self):
        self.assertEqual(stages(self.feedback("failed"))["user_test"]["status"], "blocked")

    def test_unchanged_pcb_does_not_allow_a_different_image(self):
        binary = self.root / "changed.bin"
        binary.write_bytes(b"synthetic-image")
        self.store.record(dict(stage="firmware", base_revision=1, status="completed", blockers=[],
                          note="test", evidence=[proof(binary, "firmware_image")]), self.root)
        old = stages(self.state)["agent_test"]
        with self.assertRaisesRegex(ValueError, "fresh run"):
            import_simulation(self.store, READY / "session.json", "agent", 2)
        log = self.root / "agent.txt"
        log.write_text("different synthetic log", encoding="utf-8")
        records = deepcopy(old["evidence"]) + [proof(log, "agent_execution")]
        original = read_json(self.store.root / records[0]["path"])
        original["observation_sha256"]["agent"] = [sha(log)]
        report = self.root / "synthetic-run.json"
        write_json(report, original)
        records[0] = proof(report, "tool_execution")
        with self.assertRaisesRegex(ValueError, "firmware image differs"):
            self.store.record(dict(stage="agent_test", base_revision=2, status="completed", blockers=[],
                              note="test", evidence=records), self.store.root)
        self.assertEqual(self.store.load()["revision"], 2)

    def test_pure_interface_scope_and_direct_board_dependencies(self):
        d = deepcopy(self.state["delivery"])
        d["test_scope"] = "interface_only"
        state = dict(self.state, delivery=d)
        self.assertNotIn("agent_test", preview(state, self.change("mechanical"))[1])
        d.update(form="development_board", custom_pcb=False, purchased=[])
        with self.assertRaisesRegex(ValueError, "identity"):
            configuration(d, state["firmware"])
        self.assertEqual(dependency_graph(state)["physical"], ["user_test"])
        state["firmware"]["runnable"] = False
        self.assertEqual(dependency_graph(state)["physical"], ["agent_test"])

    def test_reference_permission_and_verified_design_must_agree(self):
        d, f = self.state["delivery"], self.state["firmware"]
        configuration(d, dict(f, modification="unspecified"))
        with self.assertRaisesRegex(ValueError, "permission"):
            configuration(d, dict(f, modification="not_applicable"))
        change = self.change("documentation")
        change["configuration"] = dict(delivery=d, firmware=dict(f, modification="unspecified"))
        result = self.store.change(change)
        self.assertEqual(stages(result)["requirements"]["status"], "stale")
        self.assertEqual(stages(result)["user_test"]["status"], "stale")
