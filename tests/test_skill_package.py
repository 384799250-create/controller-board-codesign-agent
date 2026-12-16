"""Portable distribution checks; these do not assert host-model behavior."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


class SkillPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="codesign skill ")
        cls.base = Path(cls.temp.name).resolve()
        cls.bundle = cls.base / "portable skill"
        cls.archive = cls.base / "skill.zip"
        cls.caller = cls.base / "caller project"
        cls.caller.mkdir()
        # An unrelated caller module must not shadow the packaged tool.
        (cls.caller / "codesign_agent.py").write_text("raise RuntimeError('wrong runtime')\n", encoding="utf-8")
        cls.env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        result = subprocess.run([sys.executable, str(ROOT / "tools/package-skill.py"),
                                 "--output", str(cls.bundle), "--archive", str(cls.archive)],
                                cwd=cls.caller, env=cls.env, capture_output=True, encoding="utf-8")
        if result.returncode:
            cls.temp.cleanup()
            raise RuntimeError(result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(self.bundle / "scripts/run_tool.py"), *map(str, args)],
                              cwd=self.caller, env=self.env, capture_output=True, encoding="utf-8")

    def test_manifest_and_zip_preserve_source_and_historical_bytes(self):
        manifest = json.loads((self.bundle / "package-manifest.json").read_text(encoding="utf-8"))
        with zipfile.ZipFile(self.archive) as archive:
            self.assertFalse(any("__pycache__" in p or p.endswith(".pyc") for p in archive.namelist()))
            for name, digest in manifest["files_sha256"].items():
                self.assertEqual(hashlib.sha256((self.bundle / name).read_bytes()).hexdigest(), digest, name)
                self.assertEqual(hashlib.sha256(archive.read("controller-board-codesign/" + name)).hexdigest(), digest, name)
        index = json.loads((self.bundle / "runtime/codesign_agent/catalog/verification-cases.json").read_text(encoding="utf-8"))
        for case in index["cases"]:
            self.assertEqual(hashlib.sha256((self.bundle / "runtime" / case["report"]).read_bytes()).hexdigest(), case["sha256"])

    def test_bundled_runtime_and_relative_outputs_work_outside_checkout(self):
        locate = self.run_tool("locate")
        self.assertEqual(locate.returncode, 0, locate.stderr)
        self.assertEqual(Path(json.loads(locate.stdout)["runtime"]), self.bundle / "runtime")
        inputs = self.bundle / "runtime/examples"
        result = self.run_tool("select", inputs / "selection/s3_memory.json", "--output", "selection")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.caller / "selection/selection-report.json").read_text(encoding="utf-8"))
        history = report["recommendations"][0]["verification"]
        self.assertEqual(history["historical_cases"][0]["status"], "schematic_verified")
        self.assertTrue(all(v == "not_run" for v in history["this_project"].values()))
        result = self.run_tool("validate", inputs / "hardware/s3_gpio_breakout.json", "--output", "validation")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.caller / "validation/design-contract.json").is_file())
        result = self.run_tool("plan", inputs / "hardware/s3_n16r8_gpio.json",
                               "--selection", inputs / "selection/s3_memory.json", "--choose-model",
                               "ESP32-S3-WROOM-1-N16R8", "--output", "planning")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["eda"], "not_run")
        plan = json.loads((self.caller / "planning/plan.json").read_text(encoding="utf-8"))
        self.assertIsNone(plan["parts"][0]["lcsc_id"])
        self.assertEqual(plan["module_configuration"]["flash_kib"], 16384)

    def test_failure_codes_and_no_overwrite_are_preserved(self):
        result = self.run_tool("validate", self.bundle / "runtime/examples/specs/missing_parameter.json",
                               "--output", "blocked")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse((self.caller / "blocked/design-contract.json").exists())
        before = (self.caller / "blocked/report.json").read_bytes()
        result = self.run_tool("validate", self.bundle / "runtime/examples/specs/normal.json", "--output", "blocked")
        self.assertEqual(result.returncode, 2)
        self.assertEqual((self.caller / "blocked/report.json").read_bytes(), before)
        self.assertFalse((self.caller / "blocked/design-contract.json").exists())
        result = subprocess.run([sys.executable, str(ROOT / "tools/package-skill.py"), "--output", str(self.bundle)],
                                env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 2)

    def test_source_bridge_locates_checkout(self):
        result = subprocess.run([sys.executable, str(ROOT / "skills/controller-board-codesign/scripts/run_tool.py"), "locate"],
                                cwd=self.caller, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(json.loads(result.stdout)["runtime"]), ROOT)

    def test_v02_reference_only_hardware_survives_portable_validation(self):
        result = self.run_tool("validate", self.bundle / "runtime/examples/workflow/hardware_reference.json",
                               "--output", "workflow-validation")
        self.assertEqual(result.returncode, 0, result.stderr)
        contract = json.loads((self.caller / "workflow-validation/design-contract.json").read_text(encoding="utf-8"))
        self.assertEqual(contract["contract_version"], "0.2")
        self.assertIsNone(contract["firmware"])
        self.assertEqual(contract["workflow"]["entry"], "mixed")
        self.assertEqual(contract["workflow"]["reference_modification"], "forbidden")
        self.assertEqual(contract["interface_bindings"][0]["symbol"], "OUTPUT_ENABLE")

    def test_codesign_sources_and_pulldown_plan_are_portable_without_build_cache(self):
        case = self.bundle / "runtime/examples/behavior/logic-output-4-codesign"
        for name in ("src/main.c", "src/logic_control.c", "src/logic_control.h", "src/board_config.h",
                     "src/CMakeLists.txt", "CMakeLists.txt", "platformio.ini", "sdkconfig.defaults",
                     "partitions.csv", "sync_contract.py", "tests/test_logic.c"):
            self.assertTrue((case / "firmware" / name).is_file(), name)
        self.assertFalse(any(".pio" in p.parts for p in self.bundle.rglob("*")))
        result = self.run_tool("plan", case / "hardware.json", "--output", "pulldown-plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads((self.caller / "pulldown-plan/plan.json").read_text(encoding="utf-8"))
        self.assertEqual(len(plan["parts"]), 13)
        self.assertEqual(len(plan["pulldowns"]), 4)

    def test_reference_source_does_not_force_firmware_output_in_portable_case(self):
        case = self.bundle / "runtime/examples/behavior/reference-console"
        self.assertTrue((case / "verify.py").is_file())
        result = self.run_tool("plan", case / "hardware.json", "--output", "reference-hardware-plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads((self.caller / "reference-hardware-plan/plan.json").read_text(encoding="utf-8"))
        contract = plan["contract"]
        self.assertIsNone(contract["firmware"])
        self.assertFalse(contract["workflow"]["generate_firmware"])
        self.assertEqual(contract["workflow"]["reference_source"], "reference_console")
        self.assertEqual(contract["workflow"]["reference_modification"], "forbidden")
        self.assertEqual(len(contract["workflow"]["locked_components"]), 6)


    def test_adapted_console_preserves_upstream_config_license_and_local_components(self):
        case = self.bundle / "runtime/examples/behavior/reference-console-adapt"
        for name in ("src/Kconfig.projbuild", "LICENSE", ".gitignore", "components/cmd_system/cmd_system_common.c",
                     "components/cmd_wifi/cmd_wifi.c", "components/cmd_nvs/cmd_nvs.c",
                     "src/board_commands.c", "src/board_control.c", "partitions.csv"):
            self.assertTrue((case / "firmware" / name).is_file(), name)
        self.assertTrue((case / "adaptation.patch").is_file())
        result = self.run_tool("validate", case / "design.json", "--output", "adapt-total-validation")
        self.assertEqual(result.returncode, 0, result.stderr)
        contract = json.loads((self.caller / "adapt-total-validation/design-contract.json").read_text(encoding="utf-8"))
        self.assertTrue(contract["workflow"]["generate_firmware"])
        self.assertEqual(contract["workflow"]["reference_modification"], "allowed")
        self.assertEqual(contract["firmware"], {"framework_fact": "framework"})


    def test_revision_gate_and_shared_header_work_outside_checkout(self):
        case = self.bundle / "runtime/examples/behavior/change-sync"
        self.assertTrue((self.bundle / "runtime/docs/changes.md").is_file())
        result = self.run_tool("changes", case / "design.json", "--baseline", case / "baseline.json", "--output", "revision-report")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.caller / "revision-report/change-report.json").read_text(encoding="utf-8"))
        self.assertEqual({b["symbol"] for b in report["binding_changes"]}, {"OUTPUT_1", "OUTPUT_3"})
        result = self.run_tool("plan", case / "hardware.json", "--baseline", case / "baseline-hardware.json", "--output", "revision-plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads((self.caller / "revision-plan/plan.json").read_text(encoding="utf-8"))
        self.assertIn("U1.6", plan["nets"]["OUT_1"])
        result = subprocess.run([sys.executable, str(case / "sync_interfaces.py")], cwd=self.caller,
                                env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    def test_mixed_pcb_recipe_and_config_repair_are_portable(self):
        case = self.bundle / "runtime/examples/behavior/mixed-controller"
        for name in ("pcb/import.js", "pcb/layout.js", "pcb/layout-plan.json", "pcb/route-start.js",
                     "pcb/route-status.js", "pcb/readback.js", "pcb/export.js", "pcb/verify_gerber.py",
                     "source-map.json", "physical-test.md", "firmware/sync_contract.py"):
            self.assertTrue((case / name).is_file(), name)
        self.assertTrue((self.bundle / "runtime/docs/pcb-delivery.md").is_file())
        self.assertTrue((self.bundle / "runtime/tools/cli-probe/normalize-pcb-config.py").is_file())
        result = self.run_tool("validate", case / "design.json", "--output", "mixed-total")
        self.assertEqual(result.returncode, 0, result.stderr)
        contract = json.loads((self.caller / "mixed-total/design-contract.json").read_text(encoding="utf-8"))
        self.assertEqual(contract["workflow"]["locked_components"], ["output_header"])
        self.assertEqual(contract["workflow"]["entry"], "mixed")
        self.assertTrue(contract["workflow"]["generate_firmware"])
        result = subprocess.run([sys.executable, str(case / "firmware/sync_contract.py")], cwd=self.caller,
                                env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_production_review_and_fixture_snapshot_work_outside_checkout(self):
        fixture=self.bundle/'runtime/examples/production/fixture/candidate.json'
        out=self.caller/'production-review'
        result=self.run_tool('production','prepare',fixture,'--output',out)
        self.assertEqual(result.returncode,0,result.stderr)
        review=json.loads((out/'review.json').read_text(encoding='utf-8'))
        evidence=out/'fixture-proof.txt';evidence.write_text('SYNTHETIC TEST FIXTURE ONLY - NO FACTORY APPROVAL',encoding='utf-8')
        review['evidence']=[dict(id='fixture_proof',kind='test_fixture',path=evidence.name,
            sha256=hashlib.sha256(evidence.read_bytes()).hexdigest(),source='portable software test',excerpt='synthetic test only')]
        for check in review['checks']:
            check.update(status='accepted',evidence_ids=['fixture_proof'],reviewed_by='software test',reviewed_at='2026-12-06T12:00:00+00:00',note='simulation only')
        (out/'review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        frozen=self.caller/'production-fixture-snapshot'
        result=self.run_tool('production','freeze',out/'review.json','--output',frozen)
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads(result.stdout);self.assertFalse(report['release_eligible_from_records'])
        self.assertEqual(report['snapshot'],'test-fixture-snapshot.zip')
        result=self.run_tool('production','check',frozen/'review-record.json','--output',self.caller/'snapshot-recheck')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'],'test_fixture_records_complete')
        self.assertTrue((self.bundle/'runtime/docs/production-review.md').is_file())
        self.assertEqual(json.loads((self.bundle/'package-manifest.json').read_text())['package_version'],'0.22')

    def test_transient_replay_includes_both_boards_without_a_solver(self):
        arc=self.bundle/"runtime/artifacts/behavior/2026-12-13-pcb-electrical"
        files={p.relative_to(arc).as_posix() for p in arc.rglob("*") if p.is_file()}
        self.assertEqual(files,set(json.loads((arc/"SHA256.json").read_text())["files_sha256"])|{"SHA256.json"})
        self.assertFalse(any(f.lower().endswith((".exe",".dll",".7z",".pdf")) for f in files))
        for board in ("en","kit"):
            self.assertTrue((arc / board / "index.html").is_file())
            self.assertTrue((arc / board / "rail-weak/curve.dat.gz").is_file())
        self.assertTrue((self.bundle/"runtime/codesign_agent/web/circuit.html").is_file())

    def test_both_workflow_histories_and_electrical_artifacts_are_portable(self):
        runtime = self.bundle / "runtime"
        script = runtime / "examples/behavior/pcb-electrical/workflow.py"
        for name in ("workflow-study.js", "workflow-study.css", "circuit.html", "circuit.css", "circuit.js"):
            self.assertTrue((runtime / "codesign_agent/web" / name).is_file())
        for tag, risks in (("en",5),("kit",4)):
            output = self.caller / ("portable flow " + tag)
            result = subprocess.run([sys.executable, str(script), tag, "--output", str(output)],
                                    cwd=self.caller, env=self.env, capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual((report["revision"], report["review"], report["electrical"]), (13,risks,"blocked"))
            checked = self.run_tool("workflow","check",output)
            self.assertEqual(checked.returncode,0,checked.stderr)
            self.assertEqual(json.loads(checked.stdout)["stages"]["manufacturing"],"blocked")

    def test_bench_includes_real_ipc_and_prepares_outside_repository(self):
        runtime = self.bundle / "runtime"
        ipc = runtime / "artifacts/behavior/2026-12-13-native-revision/pcb/release/ipc356.ipc"
        self.assertEqual(hashlib.sha256(ipc.read_bytes()).hexdigest(),
                         "6d80f76a0dfb55d2c36ec3d278eb0af36b52cb00ad7a026298cc83e5b3c1cf87")
        folder = self.caller / "physical plan"
        script = runtime / "examples/behavior/pcb-bench/prepare.py"
        result = subprocess.run([sys.executable, str(script), "kit", "--output", str(folder)],
                                cwd=self.caller, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((folder/"index.html").is_file())
        replay = self.run_tool("bench", "verify", folder)
        self.assertEqual(replay.returncode, 0, replay.stderr)
        report = json.loads(replay.stdout)
        self.assertEqual((report["steps"], report["pads"], report["physical"]), (7, 18, "not_run"))

    def test_scope_replays_reviewable_scl_pulse_outside_checkout_without_signoff(self):
        runtime = self.bundle / "runtime"
        plan = self.caller / "kit scope plan"
        capture = self.caller / "SCL short"
        prepare = runtime / "examples/behavior/pcb-bench/prepare.py"
        study = runtime / "artifacts/behavior/2026-12-13-pcb-electrical/kit"
        result = subprocess.run([sys.executable, str(prepare), "kit", "--output", str(plan)],
                                cwd=self.caller, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_tool("scope", "replay", "--plan", plan, "--study", study,
                               "--case", "bus-width", "--output", capture)
        self.assertEqual(result.returncode, 0, result.stderr)
        checked = self.run_tool("scope", "verify", capture, "--plan", plan)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        report = json.loads(checked.stdout)
        self.assertEqual(json.loads(result.stdout), report)
        self.assertEqual((report["source"], report["step"], report["flags"]),
                         ("simulation", "K04", ["SCL_HIGH"]))
        self.assertAlmostEqual(report["metrics"]["SCL"]["high_us"]["value"], 3.958217, places=5)
        self.assertEqual((report["physical_acceptance"], report["approvals"]), ("pending", "none"))
        for name in ("scope.html", "scope.css", "scope.js", "scope-plot.js"):
            self.assertTrue((runtime / "codesign_agent/web" / name).is_file())

    def test_native_revision_replays_from_portable_files(self):
        case = self.bundle / 'runtime/examples/behavior/native-revision'
        result = subprocess.run([sys.executable, str(case/'verify.py')], cwd=self.caller,
                                env=self.env, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary['gpio'], [6,5,4,7])
        self.assertEqual((summary['j2_lock'],summary['native_tracks'],summary['editor_tracks']), (True,188,184))
        self.assertEqual((summary['agent_record'],summary['user'],summary['production']), ('passed','pending','blocked'))
        self.assertTrue((self.bundle/'runtime/codesign_agent/eda/revise.js').is_file())

    def test_expansion_replay_is_portable_and_private_history_is_excluded(self):
        arc = self.bundle / "runtime/artifacts/behavior/2026-12-13-devkit-temperature"
        case = self.bundle / "runtime/examples/behavior/devkit-temperature"
        files = {f.relative_to(arc).as_posix() for f in arc.rglob("*") if f.is_file()}
        listed = json.loads((arc / "SHA256.json").read_text(encoding="utf-8"))
        self.assertEqual(files, set(listed["portable"]) | {"SHA256.json"})
        self.assertFalse(any(name.startswith(("draft/", "library/")) or ".pio/" in name for name in files))
        self.assertTrue((case / "ready/project/hardware/pcb/release/ipc356.ipc").is_file())
        result = subprocess.run([sys.executable, str(case / "verify.py")], cwd=self.caller,
                                env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary["eco_drc_counts"], [5, 0])
        self.assertEqual((summary["agent_wokwi"], summary["user"], summary["production"]),
                         ("not_run", "pending", "blocked"))
        result = self.run_tool("simulation", "check", case / "ready/session.json", "--output", "kit-check")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["firmware_sha256"], summary["merged_images"]["0x49"])

    def test_wokwi_ready_project_keeps_native_jlc_files_and_pending_user(self):
        ready=self.bundle/'runtime/examples/behavior/mixed-controller/simulation/ready'
        result=self.run_tool('simulation','check',ready/'session.json','--output',self.caller/'simulation-check')
        self.assertEqual(result.returncode,1,result.stdout+result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['user'],'pending')
        self.assertFalse(report['ready_for_pcb_finalization_from_simulation_records'])
        self.assertTrue((ready/'project/hardware/jlc-project/pcb/PCB2.epcb2').is_file())
        self.assertTrue((ready/'project/hardware/jlc-project/sch/Schematic1/P1.esch2').is_file())
        self.assertTrue((ready/'project/firmware-merged.bin').is_file())
        result=subprocess.run(['node',str(ready/'project/test-model.cjs')],cwd=self.caller,
                              capture_output=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('NOT Wokwi simulation',result.stdout)

    def test_target_pcb_package_rechecks_actual_board_outside_repository(self):
        ready=self.bundle/'runtime/examples/behavior/mixed-controller/pcb-test/ready'
        result=self.run_tool('simulation','check',ready/'session.json','--output',self.caller/'target-check')
        self.assertEqual(result.returncode,1,result.stdout+result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['acceptance_target'],'jlc_generated_pcb_with_separate_checks')
        self.assertTrue(report['target_pcb_checks_bound'])
        self.assertEqual(report['user'],'pending')
        self.assertFalse(report['ready_for_pcb_finalization_from_simulation_records'])
        self.assertTrue((ready/'project/board-test/target-pcb.svg').is_file())
        self.assertTrue((ready/'project/board-test/fabrication.zip').is_file())
        try: import shapely
        except ImportError:self.skipTest('Target CAM recheck needs optional shapely')
        result=self.run_tool('pcb-test',ready/'project/board-test/pcb-test-manifest.json',
                             '--output',self.caller/'target-cam')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['native_consistency']['physical_pads'],79)
        self.assertEqual(report['cam_connectivity']['nets'],10)
        self.assertEqual(report['whole_board_simulation'],'not_available_in_wokwi')

    def test_portable_assembly_input_replay(self):
        target = self.caller / 'kit-inspection'
        runtime = self.bundle / 'runtime'
        example = runtime / 'examples/behavior/pcb-assembly/inspect_board.py'
        result = subprocess.run([sys.executable, str(example), 'kit', '--output', str(target)],
                                cwd=self.caller, env=self.env, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        checked = self.run_tool('assembly', 'verify', target)
        self.assertEqual(checked.returncode, 0, checked.stdout+checked.stderr)
        result = json.loads(checked.stdout)
        self.assertTrue(result['verified'])
        self.assertEqual(result['paste_beyond_mask'], 4)
        self.assertFalse(result['manufacturing_release'])

    def test_workflow_assets_and_records_are_portable_without_model_service(self):
        ready=self.bundle/'runtime/examples/workflow-project/ready'
        for name in ('workflow.html','workflow.css','workflow.js','assembly.html','assembly.css','assembly.js','studio.js','studio.css','studio.html','studio-licenses.txt'):
            self.assertTrue((self.bundle/'runtime/codesign_agent/web'/name).is_file(),name)
        self.assertTrue((self.bundle/'runtime/docs/hardware-delivery.md').is_file())
        result=self.run_tool('workflow','check',ready)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['stages']['user_test'],'awaiting_user')
        self.assertEqual(report['stages']['manufacturing'],'blocked')
        self.assertEqual(report['stages']['physical'],'pending')
        # The source recipe also rebuilds the real-record workflow outside the
        # checkout, using packaged sources rather than old absolute repo paths.
        result=subprocess.run([sys.executable,str(ready.parent/'prepare_mixed.py'),'--output',str(self.caller/'new-workflow')],
                              cwd=self.caller,env=self.env,capture_output=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__ == "__main__":
    unittest.main()
