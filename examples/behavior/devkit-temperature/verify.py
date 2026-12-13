"""Replay the JLCEDA expansion example offline. No external actions or approvals."""

import argparse
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

CASE = Path(__file__).resolve().parent
ROOT = CASE.parents[2]
ARC = ROOT / "artifacts/behavior/2026-12-13-devkit-temperature"
sys.path.insert(0, str(ROOT))
from codesign_agent.devkit_board import address_patch, sheet_identity
from codesign_agent.devkit_firmware import (
    PCB_INPUTS,
    profile,
    verify_build,
    verify_hardware,
)
from codesign_agent.native_revision import (
    PCB,
    SCH,
    check_manifest,
    check_pcb,
    check_schematic,
    document,
    revision_plans,
    schematic_edits,
    tree_hashes,
    verify_export,
)
from codesign_agent.planner import build_plan
from codesign_agent.production import check as review
from codesign_agent.production import need, read_json, sha
from codesign_agent.revise import check_tables
from codesign_agent.simulation import check


def check_eco(last, report, rb):
    eco = read_json(last / "readback-016-eco.json")["drc"]
    route = read_json(last / "readback-017-route.json")["drc"]
    need(
        eco == report["eco_drc_before_route"]
        and eco["state"] == "failed"
        and eco["totalCount"] == len(eco["violations"]) == 5
        and all(
            d["state"] == "passed" and d["totalCount"] == d["failedItems"] == 0 and not d["violations"]
            for d in (route, rb["drc"])
        ),
        "Expected a real failed ECO followed by clean reroute and reopen",
    )


def revision(arc):
    first, last = arc / "initial", arc / "revision"
    previous, current = read_json(CASE / "initial.json"), read_json(CASE / "design.json")
    before, after, change = revision_plans(previous, current, pcb=True)
    old_report = read_json(first / "board-report.json")
    report = read_json(last / "revision-report.json")
    archived = read_json(last / "change-report.json")
    need(
        previous == read_json(last / "baseline.json")
        and dict(archived, required_actions=change["required_actions"]) == change
        and set(archived["required_actions"]) < set(change["required_actions"])
        and change == read_json(arc / "checks/current-change.json"),
        "Unexplained revision or recheck policy change",
    )
    name = report["manifest"]
    ids = report["documents"]
    src, dst = first / "project", last / "project"
    need(
        name == old_report["manifest"]
        and ids == old_report["documents"]
        and report["source_sha256"] == old_report["project_sha256"] == tree_hashes(src)
        and {k for k, v in tree_hashes(dst).items() if v != report["source_sha256"][k]} == {name, SCH, PCB},
        "Revision is not based on this exact nine-file project",
    )
    check_manifest(src / name, dst / name, ids, True)
    source = document(src / SCH, "SCH_PAGE", ids["pageId"])
    original = read_json(last / "readback-006-before-sch.json")
    revised = read_json(last / "readback-026-reopened-sch.json")
    edits = schematic_edits(source, original["pins"], before, after)
    texts = check_schematic(source, document(dst / SCH, "SCH_PAGE", ids["pageId"]), edits)
    expected = [
        dict(t, content=edits["caption"]["to"]) if t["id"] == edits["caption"]["id"] else t
        for t in original["texts"]
    ]
    need(
        edits == report["edits"]
        and len(texts) == 7
        and texts == report["retained_texts"]
        and revised["texts"] == expected
        and revised["pins"] == original["pins"]
        and all(r["passed"] is True and not r["drc"] for r in (original, revised)),
        "Wrong schematic modification, annotation or reopening",
    )
    native = document(src / PCB, "PCB", ids["pcbId"])
    patch = address_patch(native, before)
    rb = read_json(last / "pcb/final-readback.json")
    components = {c["designator"]: c for c in rb["components"]}
    delta = check_pcb(
        native, document(dst / PCB, "PCB", ids["pcbId"]), patch, components["U1"]["id"], expansion=True
    )
    need(
        patch == read_json(last / "route-plan.json")
        and delta == report["copper_delta"]
        and delta["locked_components"] == [components["J1"]["id"]]
        and components["J1"]["locked"] is True
        and delta["retained_tracks"] == 27
        and len(delta["removed"]) == len(delta["added"]) == 1,
        "J1 lock, A0 copper or retained traces differ",
    )
    check_eco(last, report, rb)
    for folder, label, n in (
        (first, "final", "018-reopened"),
        (last, "before", "007-before"),
        (last, "final", "027-reopened"),
    ):
        need(
            read_json(folder / f"readback-{n}-pcb.json")["readback"]
            == read_json(folder / f"pcb/{label}-editor.json")
            == read_json(folder / f"pcb/{label}-readback.json"),
            "Readback differs from actual editor response",
        )
    need(
        report["firmware"] == "rebuild_required"
        and report["simulation"] == "not_run"
        and all(
            r["user"] == "pending" and r["production"] == "blocked" and r["physical"] == "not_run"
            for r in (report, old_report)
        ),
        "Unexpected claim in native reports",
    )
    return delta


def verify_archive(arc):
    index = read_json(arc / "SHA256.json")
    files = index["files_sha256"]
    subset = set(index["portable"])
    actual = {f.relative_to(arc).as_posix() for f in arc.rglob("*") if f.is_file()}
    actual.remove("SHA256.json")
    need(
        len(subset) == len(index["portable"])
        and subset < set(files)
        and actual in (set(files), subset)
        and all(not (arc / p).is_symlink() and sha(arc / p) == files[p] for p in actual),
        "Incomplete or changed evidence archive",
    )
    return len(actual)


def replay(arc=ARC):
    verified = verify_archive(arc)
    ready = CASE / "ready"
    session = read_json(ready / "session.json")
    sim = check(session, ready)
    need(
        sim == read_json(ready / "simulation-report.json")
        and sim["target_pcb_checks_bound"] is True
        and (sim["agent"], sim["user"]) == ("not_run", "pending")
        and not sim["digital_scenarios_complete"]
        and sim["unverified_physical_scope"] == ["bypass"]
        and not sim["ready_for_pcb_finalization_from_simulation_records"],
        "Digital run, user feedback or C1 incorrectly reported",
    )
    builds = {}
    for folder, rev, spec in (("initial", "48", "initial.json"), ("revision", "49", "design.json")):
        hw, app = arc / folder, arc / ("app" + rev)
        data = read_json(CASE / spec)
        plan, sheet, board = verify_hardware(data, hw)
        values = profile(data, sheet, board)
        need(
            values == [8, 9, int(rev, 16), 100000]
            and "[SUCCESS]" in (app / "target-build.txt").read_text(encoding="utf-8"),
            "Missing target build or wrong profile",
        )
        result = verify_build(values, app / "firmware", app / "build-proof")
        builds["0x" + rev] = result["merged_sha256"]
    project = ready / "project"
    need(
        builds["0x49"] == sim["firmware_sha256"] != builds["0x48"]
        and sim["design_sha256"] == sha(CASE / "design.json")
        and sim["pcb_source_sha256"] == {k: sha(hw / name) for k, name in PCB_INPUTS.items()}
        and all(sha(hw / p) == v for p, v in tree_hashes(project / "hardware").items())
        and all(sha(app / "build-proof" / p) == v for p, v in tree_hashes(project / "build-proof").items()),
        "Simulation bundle is not the final board and build",
    )
    delta = revision(arc)
    checks = arc / "checks"
    lint = read_json(checks / "wokwi-lint.json")
    run = read_json(checks / "report.json")
    need(
        lint["exit_code"] == 0
        and lint["diagram_sha256"] == sha(project / "diagram.json")
        and lint["candidate_sha256"] == sim["candidate_sha256"]
        and run["matches_reviewed_bytes"] is True
        and len(run["steps"]) == 9
        and all(step["exit_code"] == 0 for step in run["steps"])
        and len(run["inputs"]) == 8
        and all(sha(CASE / k) == v for k, v in run["inputs"].items())
        and len(run["outputs"]) == 3
        and all(sha(CASE / "model" / k) == v for k, v in run["outputs"].items())
        and run["header_sha256"] == sha(CASE.parent / "mixed-controller/simulation/wokwi-api.h")
        and "PASS 65536" in (checks / "host-run.stdout.txt").read_text(encoding="utf-8"),
        "Driver, protocol, Chips API or lint evidence differs",
    )
    return dict(
        status="offline_replay_passed",
        archive_files=verified,
        controller=plan["purchased"]["controller"],
        revision=plan["purchased"]["revision"],
        candidate=sim["candidate_sha256"],
        merged_images=builds,
        j1_locked=True,
        retained_tracks=delta["retained_tracks"],
        eco_drc_counts=[5, 0],
        agent_wokwi=sim["agent"],
        user=sim["user"],
        production="blocked",
        physical="not_run",
        new_eda_or_wokwi_run=False,
    )


def check_sheets(arc):
    for folder, length in (("schematic", 100), ("hardware-only-75mm", 75)):
        root = arc / folder
        source = read_json(root / "input.json")
        plan = build_plan(source)
        log = read_json(root / "generation-report.json")
        rb = read_json(root / "readback-045-verify-reopened.json")
        fmt = read_json(root / "readback-040-format.json")
        parts = verify_export(read_json(root / "exports/netlist.enet"), plan)
        sheet_identity(document(root / "project" / SCH, "SCH_PAGE", log["page_id"]), plan)
        check_tables(root / "exports", parts)
        need(
            log["status"] == "schematic_verified"
            and log["session_cleanup"] == "passed"
            and log["checks"]["firmware_build"] == log["checks"]["pcb"] == "not_run"
            and fmt["ok"]
            and fmt["summary"] == log["format_summary"]
            and not fmt["summary"]["error"]
            and log["parts"] == parts
            and rb["actualNets"] == log["actual_nets"]
            and {k: sorted(v) for k, v in rb["actualNets"].items()}
            == {k: sorted(v) for k, v in plan["nets"].items()}
            and not rb["drc"]
            and rb["passed"]
            and rb["consistency"]["ok"]
            and any(f"{length} mm harness" in row[0] for row in plan["annotations"]),
            "Unverified schematic",
        )
        if length == 75:
            options = source["workflow"]
            need(
                options["generate_firmware"] is False
                and options["reference_source"] == "ref_driver"
                and options["reference_modification"] == "unspecified",
                "Hardware-only options changed",
            )
        else:
            need(
                source == read_json(CASE / "initial.json")
                and log["input_sha256"] == sha(CASE / "initial.json")
                and tree_hashes(root / "project")
                == read_json(arc / "initial/board-report.json")["source_sha256"],
                "Initial layout input differs from saved schematic",
            )
    initial = arc / "initial"
    raw = initial / "editor-project"
    final = initial / "project"
    fmt = read_json(initial / "readback-009-first-format.json")
    norm = runpy.run_path(str(ROOT / "tools/cli-probe/normalize-pcb-config.py"))["normalize"]
    corrected, audit = norm((raw / PCB).read_bytes(), client_version=log["cli_version"], preference_config="")
    files = tree_hashes(final)
    need(
        not fmt["ok"]
        and fmt["summary"]["error"] == audit["change_count"] == 5
        and {r["fileLine"] for r in fmt["problems"] if r["severity"] == "error"}
        == {c["line"] for c in audit["changes"]}
        and audit == read_json(initial / "config-repair.json")
        and corrected == (final / PCB).read_bytes()
        and tree_hashes(raw) == {**files, PCB: sha(raw / PCB)},
        "Unexpected format repair",
    )


def check_repeated_revision(arc):
    first, last = arc / "reproduction/board04", arc / "reproduction/revision02"
    baseline = read_json(first / "board-report.json")
    report = read_json(last / "revision-report.json")
    ids = report["documents"]
    official = read_json(arc / "revision/revision-report.json")
    need(
        report["status"] == "board_revised"
        and ids == baseline["documents"]
        and ids["pcbId"] != official["documents"]["pcbId"]
        and report["source_sha256"] == baseline["project_sha256"]
        and report["source_sha256"][PCB] == sha(first / "project" / PCB)
        and report["project_sha256"][PCB] == sha(last / "project" / PCB)
        and report["checks"]["original_unchanged"] is True
        and report["calls"] == len(read_json(last / "evidence-index.json")["steps"]) == 28
        and report["sessions"] == [dict(stage=s, closed=True) for s in ("baseline", "pcb", "verify")]
        and read_json(last / "change-report.json") == read_json(arc / "checks/current-change.json")
        and report["edits"] == official["edits"]
        and report["retained_texts"] == official["retained_texts"],
        "Repeated revision is not based on its independent original",
    )
    native = document(first / "project" / PCB, "PCB", ids["pcbId"])
    patch = address_patch(native, build_plan(read_json(CASE / "initial.json")))
    rb = read_json(last / "pcb/final-readback.json")
    components = {c["designator"]: c for c in rb["components"]}
    delta = check_pcb(
        native,
        document(last / "project" / PCB, "PCB", ids["pcbId"]),
        patch,
        components["U1"]["id"],
        expansion=True,
    )
    need(
        patch == read_json(last / "route-plan.json")
        and delta == report["copper_delta"]
        and delta["locked_components"] == [components["J1"]["id"]]
        and components["J1"]["locked"] is True
        and delta["retained_tracks"] == 27
        and len(delta["removed"]) == len(delta["added"]) == 1
        and rb == read_json(last / "readback-027-reopened-pcb.json")["readback"],
        "Repeated revision did not preserve the locked header and copper",
    )
    check_eco(last, report, rb)


def full_replay(summary, arc=ARC):
    from codesign_agent.artwork import copper, drills, mask_geometry
    from codesign_agent.devkit_cam import layers
    from codesign_agent.devkit_probe import check_points
    from codesign_agent.pcb_test import decode_native, run

    mfg = runpy.run_path(str(CASE / "manufacturing.py"))
    check_sheets(arc)
    old, new = arc / "initial", arc / "revision"

    def artwork(hw):
        return layers({k: hw / v for k, v in PCB_INPUTS.items()})[0]

    check_repeated_revision(arc)
    layers_by_version = {"initial": artwork(old), "revision": artwork(new)}
    with tempfile.TemporaryDirectory(prefix="kit-check-") as tmp:
        for folder in (
            "initial",
            "revision",
            "reproduction/board03",
            "reproduction/board04",
            "reproduction/revision02",
        ):
            hw = arc / folder
            pcb = run(read_json(hw / "pcb-test-manifest.json"), hw, Path(tmp) / hw.name)
            check_points(
                decode_native(hw / "project" / PCB), hw / PCB_INPUTS["gerber"], hw / "pcb/release/ipc356.ipc"
            )
            if hw in (old, new):
                need(pcb == read_json(hw / "pcb-check/pcb-test-report.json"), "Recomputed board differs")
                continue
            need(pcb == read_json(hw / "offline-pcb-test-report.json"), "Missing offline reproduction")
            version = "revision" if hw.name == "revision02" else "initial"
            if version == "initial":
                need(
                    read_json(hw / "board-report.json")["status"]
                    == ("failed" if hw.name == "board03" else "board_verified"),
                    "Original result changed",
                )
            reference = layers_by_version[version]
            comparison = {}
            for name, text in artwork(hw).items():
                a = reference[name]
                if name.endswith(".DRL"):
                    need(sorted(drills(a)) == sorted(drills(text)), "Changed drilling")
                    comparison[name] = dict(same_holes=len(drills(a)))
                else:
                    conv = (lambda t: mask_geometry(t)[0]) if name.endswith((".GTS", ".GBS")) else copper
                    difference = conv(a).symmetric_difference(conv(text)).area
                    need(difference == 0, "Different reproduced artwork: " + name)
                    comparison[name] = dict(difference_mm2=difference)
            need(comparison == read_json(hw / f"comparison-to-{version}.json"), "Wrong repeated CAM comparison")
        out = Path(tmp) / "mfg"
        result = mfg["make"](old, new, out)
        for folder in ("baseline", "review"):
            archived = arc / "manufacturing" / folder
            production = review(read_json(archived / "review.json"), archived)
            need(
                production
                == read_json(archived / "production-report.json")
                == read_json(out / folder / "production-report.json")
                and production["status"] == "blocked"
                and not production["accepted_checks"]
                and len(production["blockers"]) == 9,
                "Manufacturing review mismatch",
            )
        need(
            read_json(out / "cam-delta.json") == read_json(arc / "manufacturing/cam-delta.json"),
            "Changed layer comparison differs",
        )
    for kind in ("model", "pair"):
        output = subprocess.check_output(["node", CASE / "model" / f"test-{kind}.cjs"], cwd=CASE, timeout=30)
        need(
            json.loads(output)
            == read_json(arc / f"checks/{kind}.json")
            == read_json(arc / f"checks/test-{kind}.stdout.txt"),
            "Local WASM check changed",
        )
    summary.update(
        recomputed_cam_boards=5,
        independent_revisions=2,
        contacts=17,
        plated_holes=11,
        nets=4,
        manufacturing_blockers=result["open"],
        changed_layers=result["changed"],
        delta_mm2=result["delta_mm2"],
        model_and_driver="local_wasm_passed",
        hardware_only_mm=75,
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full",
        action="store_true",
        help="Recalculate CAM, manufacturing and local WASM (Shapely, Node; optional Pillow)",
    )
    args = parser.parse_args()
    result = replay()
    if args.full:
        full_replay(result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
