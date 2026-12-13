"""Offline checks for the 2026-12-12 review. Never write an EDA project or a live workflow."""
import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from codesign_agent.changes import compare_specs
from codesign_agent.planner import build_plan
from codesign_agent.selection import select_modules
from codesign_agent.spec import validate

REVIEW = ROOT / "artifacts/behavior/2026-12-12-reassessment"
MIXED = ROOT / "examples/behavior/mixed-controller"
ARCHIVE = ROOT / "artifacts/behavior/2026-12-06-mixed-controller"
MODEL = "ESP32-S3-WROOM-1-N8R2"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify_schematic(case=REVIEW / "n8r2", *, corrected=False):
    """Compare archived CLI data with a fresh selection, plan and the authored pin requirements."""
    manifest = read(case / "sha256.json")
    files = {p.relative_to(case).as_posix(): p for p in case.rglob("*")
             if p.is_file() and p != case / "sha256.json"}
    check(len(manifest) == 20 and manifest.keys() == files.keys(), "Unexpected review file set")
    for name, path in files.items():
        check(hashlib.sha256(path.read_bytes()).hexdigest() == manifest[name], "Hash mismatch: " + name)

    run = read(case / "run.json")
    generation = run["generation"]
    check(generation["status"] == "schematic_verified" and generation["session_cleanup"] == "passed"
          and generation["checks"]["reopen"] == "passed" and run["format"]["summary"]["error"] == 0,
          "Generation record")
    check(len(run["cli_calls"]) == 47 and all(c["ok"] for c in run["cli_calls"]), "CLI record")
    check(run["raw_spec_sha256"] == manifest["hardware.json"], "Input hash")
    check(run["cli_calls"][45]["raw_response_sha256"] == manifest["046-verify-reopened.json"],
          "Reopen response hash")
    check(run["first_drc"] == {"strictGate": True, "drc": []}, "Original DRC")
    reopened = read(case / "046-verify-reopened.json")
    value = reopened["value"]
    check(reopened["ok"] and value["passed"] and value["consistency"]["ok"]
          and value["drc"] == [] and value["componentCount"] == 11, "Reopen data")

    request = read(case / "selection.json")
    check(request["requirements"]["requested_model"]["value"] is None, "Preselected model")
    selected = select_modules(request)
    check(selected["status"] == "recommended" and selected["selected"]["model"] ==
          read(case / "selection-report.json")["selected"]["model"] == MODEL, "Selection")
    spec = read(case / "hardware.json")
    check(validate(spec)["status"] == "spec_checks_passed", "Hardware input")
    plan = build_plan(spec)
    check(plan["module_configuration"] == read(case / "module-configuration.json")
          and plan["module_configuration"]["model"] == MODEL, "Module configuration")
    device = read(case / "resolution-report.json")["device"]
    check(device["uuid"] == generation["module_match"]["device_uuid"] and
          device["property"]["manufacturerId"] == MODEL and
          device["property"]["supplierId"] == "C2913204", "Library match")

    bom = {}
    with (case / "exports/bom.csv").open(encoding="utf-16", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
        check(len(rows) == 6, "BOM groups")
        for row in rows:
            refs = row["Designator"].split(",")
            check(len(refs) == int(row["Quantity"]), "BOM quantity")
            for ref in refs:
                check(ref not in bom, "Duplicate BOM reference: " + ref)
                bom[ref] = (row["Manufacturer Part"], row["Supplier Part"])

    parts, nets, pins = {}, {}, {}
    for component in read(case / "exports/netlist.enet")["components"].values():
        props = component["props"]
        ref = props["Designator"]
        check(ref not in parts, "Duplicate part: " + ref)
        parts[ref] = (props["Manufacturer Part"], props["Supplier Part"])
        for pin in component["pinInfoMap"].values():
            key = ref + "." + pin["number"]
            check(key not in pins, "Duplicate endpoint: " + key)
            pins[key] = pin
            if pin["net"]:
                nets.setdefault(pin["net"], []).append(key)

    expected = {p["designator"]: (p["expected"]["manufacturer_part"],
                                  "C2913204" if p["designator"] == "U1" else p["lcsc_id"])
                for p in plan["parts"]}
    identities = {p["designator"]: (p["manufacturer_part"], p["lcsc_id"])
                  for p in value["partIdentities"]}
    check(len(parts) == 11 and parts == identities == bom == expected, "MPN or C number")
    check(parts["J2"] == ("PZ254V-11-04P", "C492403"), "Locked header")
    for source in (plan["nets"], generation["actual_nets"], value["actualNets"]):
        check(len(nets) == 8 and nets.keys() == source.keys() and
              all(sorted(v) == sorted(source[k]) for k, v in nets.items()), "Network mismatch")
    unused = {row["endpoint"] for row in generation["unused_pins"]}
    check(unused == {k for k, pin in pins.items() if not pin["net"]} and
          {"J2.1", "J2.3"} <= unused, "Unused contacts")

    with (case / "interfaces.csv").open(encoding="utf-8-sig", newline="") as stream:
        interfaces = list(csv.DictReader(stream))
    for channel, gpio, contact, resistor in (("A", "7", "2", "R3"), ("B", "5", "4", "R4")):
        name = "TEST_" + channel
        check(set(nets[name]) == {"U1." + gpio, "J2." + contact, resistor + ".1"}
              and pins["U1." + gpio]["name"] == "IO" + gpio and resistor + ".2" in nets["GND"]
              and parts[resistor][1] == "C25804", "Channel " + channel)
        rows = {(r["component"], r["pin_name"], r["interface_symbols"]) for r in interfaces
                if r["net"].upper() == name}
        check({("controller", "GPIO" + gpio, "PROBE_" + channel),
               ("output_header", contact, "")} <= rows, "Interface " + channel)
    sheet = (case / "project/sch/Schematic1/P1.esch2").read_text(encoding="utf-8")
    if corrected:
        caption = "J2: 1=NC / 2=IO7 / 3=NC / 4=IO5"
        check(generation["output_caption"] == plan["output_caption"] == caption and caption in sheet and
              "J2: digital outputs (1..4)" not in sheet, "Incorrect J2 annotation")
        check(all(generation["checks"][k] == "passed" for k in ("uart_export", "saved_output_caption")),
              "Missing saved document or UART checks")
    return {"offline_evidence": "consistent", "files": len(files), "model": MODEL,
            "parts": len(parts), "nets": len(nets), "format": run["format"]["summary"],
            "misleading_four_output_caption": "J2: digital outputs (1..4)" in sheet,
            "new_eda_run": False, "pcb_or_firmware_generated": False}


def observe(function, *args):
    """Report a rejection, without treating either acceptance or rejection as a passing test."""
    try:
        result = function(*args)
        return "accepted" if result is None else result
    except ValueError as exc:
        return {"rejected": str(exc)}


def uart_probe(root):
    # The unmodified export and SDK configuration are always read-only.
    design = read(MIXED / "design.json")
    hardware = read(MIXED / "hardware.json")
    for doc in (design, hardware):
        tx = next(f for f in doc["facts"] if f["id"] == "uart_tx_gpio")
        check(tx["value"] == 43, "Unexpected mixed-controller baseline")
        tx["value"] = 17
    (root / "design.json").write_text(json.dumps(design), encoding="utf-8")
    fw = root / "firmware"
    (fw / "src").mkdir(parents=True)
    for name in ("sync_contract.py", "src/logic_control.h", "src/board_config.h"):
        shutil.copyfile(MIXED / "firmware" / name, fw / name)
    # Use the same shared checker as a complete Skill/repository checkout.
    import os
    proc = subprocess.run([sys.executable, "-X", "utf8", str(fw / "sync_contract.py"), "--write",
                           "--hardware-output", str(ARCHIVE / "generated"), "--sdkconfig",
                           str(ARCHIVE / "compiled/sdkconfig.resolved.txt")],
                          cwd=root, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, encoding="utf-8", timeout=30)
    header = (fw / "src/board_config.h").read_text(encoding="utf-8")
    components = read(ARCHIVE / "generated/exports/netlist.enet")["components"].values()
    module = next(c for c in components if c["props"]["Designator"] == "U1")
    return {"requested_gpio": 17, "planned": observe(lambda: build_plan(hardware)["nets"]["UART_TX"]),
            "header": [s for s in header.splitlines() if "BOARD_UART_TX_GPIO" in s],
            "board": {p["number"]: [p["name"], p["net"]] for p in module["pinInfoMap"].values()
                      if p["number"] in ("37", "10")},
            "sync_exit": proc.returncode, "sync": json.loads(proc.stdout) if not proc.returncode
            else (proc.stderr or proc.stdout).strip().splitlines()[-1:]}


def change(stage, area):
    return dict(base_revision=1, stage=stage, areas=[area], note="Isolated probe", configuration=None)


def block_pcb(store):
    state = store.record(dict(base_revision=1, stage="pcb", status="blocked", note="Isolated probe",
                              blockers=["Review target board"], evidence=[]), store.root)
    return {s["id"]: s["status"] for s in state["stages"]}


def workflow_probes(root):
    from codesign_agent import workflow as wf

    seed = ROOT / "examples/workflow-project/ready"
    copy = wf.Store(shutil.copytree(seed, root / "seed"))
    state = copy.load()
    direct = dict(state["delivery"], form="development_board", custom_pcb=False, purchased=[])
    options = dict(generate=False, reference=True, modification="forbidden", runnable=True)
    config = dict(state, delivery=direct, firmware=options)
    changed = deepcopy(state)
    changed["firmware"] = dict(generate=False, reference=False, modification="not_applicable", runnable=False)
    wf.normalize(changed)
    results = {
        "seed_copy_after_pcb_block": observe(block_pcb, copy),
        "mechanical_rechecks": wf.preview(state, change("pcb", "mechanical"))[1],
        "firmware_rechecks": wf.preview(state, change("firmware", "firmware"))[1],
        "direct_board_empty_inventory": observe(wf.configuration, direct, options),
        "direct_board_physical_deps": wf.dependency_graph(config)["physical"],
        "different_firmware_same_design_evidence": observe(lambda: bool(wf.validate(changed, seed))),
    }
    for policy in ("unspecified", "not_applicable"):
        results["reference_" + policy] = observe(wf.configuration, state["delivery"],
                                                 dict(options, modification=policy))

    # Invent only a state-machine input in the temporary directory, never a project result.
    marker = root / "synthetic.txt"
    marker.write_text("Synthetic fixture only; no user, hardware or factory action.", encoding="utf-8")
    kinds = {"agent_test": "agent_execution", "user_test": "user_feedback",
             "physical": "physical_measurement", "manufacturing": "factory_reply"}
    def proof(path, kind):
        return dict(kind=kind, description="Synthetic state only", path=path.name,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    sources = {key: hashlib.sha256(("synthetic:" + key).encode()).hexdigest()
               for key in ("pcb_native", "pcb_readback", "pcb_netlist", "fabrication", "gerber")}
    fixture = read(MIXED / "design.json")
    fixture["project"]["id"] = "fixture_only"
    fixture["project"]["title"] = "Synthetic state-machine fixture"
    design_path = root / "synthetic-design.json"
    design_path.write_text(json.dumps(fixture), encoding="utf-8")
    feedback = root / "synthetic-feedback.txt"
    feedback.write_text("Synthetic feedback; no actual user action", encoding="utf-8")
    sim = dict(project_id="fixture_only", candidate_sha256=proof(marker, "design_record")["sha256"],
               report_version="0.2", design_sha256=proof(design_path, "design_record")["sha256"],
               observation_sha256={"agent": [proof(marker, "agent_execution")["sha256"]],
                                   "user": [proof(feedback, "user_feedback")["sha256"]]},
               acceptance_target="jlc_generated_pcb_with_separate_checks", target_pcb_checks_bound=True,
               agent="passed", pcb_source_sha256=sources, firmware_sha256=proof(marker, "tool_execution")["sha256"],
               uncovered_components=[], unverified_digital_scope=[], applicability="interactive")
    payloads = {"pcb": dict(pcb_test_version="0.1", status="pcb_connectivity_checks_passed", source_files_sha256=sources),
                "agent_test": dict(sim, user="pending"),
                "user_test": dict(sim, user="accepted", digital_scenarios_complete=True,
                                  ready_for_pcb_finalization_from_simulation_records=True)}
    stages = []
    for key, _, _ in wf.STAGES:
        evidence = [proof(marker, kinds.get(key, "design_record"))]
        if key == "requirements":
            evidence = [proof(design_path, "design_record")]
        if key == "firmware":
            evidence.append(proof(marker, "firmware_image"))
        if key == "user_test":
            evidence = [proof(feedback, "user_feedback")]
        if key in payloads:
            report = root / ("synthetic-" + key + ".json")
            report.write_text(json.dumps(dict(payloads[key], synthetic=True)), encoding="utf-8")
            evidence.append(proof(report, "tool_execution"))
        stages.append(dict(id=key, status="completed", note="Synthetic", blockers=[], evidence=evidence))
    manifest = dict(workflow_version="0.1", project=dict(id="fixture_only", title="Synthetic"),
                    delivery=dict(form="module", custom_pcb=True, rationale="Synthetic", purchased=[]),
                    firmware=dict(reference=True, generate=True, runnable=True, modification="allowed"),
                    stages=stages)
    for action in ("firmware", "pcb"):
        store = wf.Store(root / ("synthetic-" + action))
        wf.prepare(manifest, root, store.root)
        if action == "firmware":
            results["synthetic_firmware_edit"] = observe(
                lambda: store.change(change("firmware", "firmware"))["revision"])
            results["synthetic_after_edit_revision"] = store.load()["revision"]
        else:
            results["synthetic_after_pcb_block"] = observe(block_pcb, store)
    return results


def probe_variants():
    from codesign_agent.pcb_test import decode_native, native_consistency
    from codesign_agent.simulation import inspect

    base = read(MIXED / "hardware.json")
    swapped = deepcopy(base)
    for pin in swapped["pins"]:
        if pin["id"] in ("contact_1", "contact_2"):
            pin["name"] = {"contact_1": "2", "contact_2": "1"}[pin["id"]]
    report = compare_specs(base, swapped)
    size = deepcopy(base)
    size["constraints"]["mechanical_fact"] = "board_size"
    size["facts"].append(dict(id="board_size", status="confirmed", value="Board shall fit within 40x40mm",
                              sources=["benchmark_request"], question=None))
    bidirectional = deepcopy(base)
    bidirectional["pins"][0]["direction"] = "inout"
    board = read(MIXED / "selection.json")
    board["requirements"]["requested_model"]["value"] = "ESP32-S3-DevKitC-1"
    ready = MIXED / "pcb-test/ready"
    candidate = read(ready / "session.json")["candidate"]
    candidate["scenarios"] = [s for s in candidate["scenarios"] if s["id"] == "vectors"]

    def inspect_reduced():
        inspect(candidate, ready)
        return "accepted"

    pcb = ARCHIVE / "pcb"
    native = decode_native(pcb / "final-project/pcb/PCB2.epcb2")
    netlist = read(pcb / "release/netlist.enet")

    def compare_readback(name):
        data = read(pcb / (name + "-readback.json"))
        return {"segments": len(data["lines"]),
                "matched_parts": observe(lambda: native_consistency(native, data, netlist)["parts"])}

    with tempfile.TemporaryDirectory(prefix="codesign-review-") as tmp:
        root = Path(tmp)
        return {
            "purpose": "Observations only. A successful probe run is NOT a passed engineering gate.",
            "swap": {"locked": read(MIXED / "inventory.json")["locked"][0]["pins"],
                     "status": report["status"], "checks": report["checks"],
                     "binding_changes": report["binding_changes"],
                     "OUT_1": observe(lambda: build_plan(swapped)["nets"]["OUT_1"])},
            "uart": uart_probe(root),
            "workflow": workflow_probes(root),
            "only_vectors_inspect": observe(inspect_reduced),
            "readbacks": {k: compare_readback(k) for k in ("reopened", "final")},
            "40mm": [validate(size)["status"], observe(lambda: build_plan(size)["recipe"])],
            "board_as_module": select_modules(board)["status"],
            "inout": validate(bidirectional)["findings"][:1],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="Also print live, isolated observations")
    args = parser.parse_args()
    output = {"schematic": verify_schematic(),
              "corrected": verify_schematic(REVIEW.parent / "2026-12-13-consistency/n8r2", corrected=True)}
    if args.probe:
        output["observations"] = probe_variants()
    print(json.dumps(output, ensure_ascii=False, indent=2))
