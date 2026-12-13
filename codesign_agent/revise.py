"""Incremental JLCEDA revision. Work only in an explicitly new local copy."""
import base64
from contextlib import contextmanager
import csv
import hashlib
from pathlib import Path
import shutil
import zipfile

from .eda_runner import Client, EdaError
from .native_revision import (PCB, SCH, check_files, check_manifest, check_pcb, check_schematic, document,
                              project_ids, revision_plans, route_plan, schematic_edits, tree_hashes, verify_export)
from .pcb_test import decode_native, native_consistency, run as test_pcb
from .production import need, read_json, sha, write_json

SCRIPT = Path(__file__).with_name("eda") / "revise.js"
FILES = {"bom": "bom.csv", "netlist": "netlist.enet", "schematic": "schematic.png",
         "placement": "placement.tsv", "pdf": "layout.pdf", "gerber": "gerber.zip", "ipc356": "ipc356.ipc"}


def export_files(folder, result, *, pcb=False):
    folder.mkdir(parents=True, exist_ok=False)
    for name, file in result["exports"].items():
        raw = base64.b64decode(file["b64"], validate=True)
        need(raw and len(raw) == file["size"], "JLCEDA export length mismatch")
        filename = "bom.tsv" if name == "bom" and pcb else FILES[name]
        (folder / filename).write_bytes(raw)
        if name in ("bom", "placement"):
            (folder / (name + "-utf8.tsv")).write_bytes(raw.decode("utf-16").encode("utf-8-sig"))


def check_tables(folder, parts, components=None):
    for key in (("bom", "placement") if components is not None else ("bom",)):
        native = key + (".csv" if components is None else ".tsv")
        need((folder / native).read_bytes().decode("utf-16") ==
             (folder / (key + "-utf8.tsv")).read_bytes().decode("utf-8-sig"), "Mismatch in native " + key)
    with (folder / "bom-utf8.tsv").open(encoding="utf-8-sig", newline="") as stream:
        seen = {}
        for row in csv.DictReader(stream, delimiter="\t"):
            names = row["Designator"].split(",")
            need(int(row["Quantity"]) == len(names), "Incorrect native BOM quantity")
            for ref in names:
                need(ref in parts and ref not in seen and row["Footprint"] and
                     all(parts[ref][key] == row[key] for key in ("Manufacturer Part", "Supplier Part")),
                     "Wrong native BOM identity: " + ref)
                seen[ref] = row["Footprint"]
        need(set(seen) == set(parts), "Missing native BOM entries")
    if components is None:
        return
    by_ref = {c["designator"]: c for c in components}
    with (folder / "placement-utf8.tsv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            ref = row["Designator"]
            need(ref in by_ref and row["Footprint"] == seen[ref], "Wrong placement identity")
            c = by_ref.pop(ref)
            need(row["Layer"] == "T" and float(row["Rotation"]) == c["rotation"] and
                 all(row[col].endswith("mm") and abs(float(row[col][:-2]) - c[k]*.0254) < .001
                     for k, col in (("x", "Mid X"), ("y", "Mid Y"))), "CPL placement mismatch: " + ref)
        need(not by_ref, "Incomplete CPL")


def fabrication(folder):
    # Keep raw manufacturer's export intact. No duplicate via drill job in the local check set.
    layers = ("TopLayer.GTL", "BottomLayer.GBL", "TopSilkscreenLayer.GTO", "BottomSilkscreenLayer.GBO",
              "TopSolderMaskLayer.GTS", "BottomSolderMaskLayer.GBS", "TopPasteMaskLayer.GTP", "BoardOutlineLayer.GKO")
    names = ["Gerber_" + k for k in layers] + ["Drill_PTH_Through.DRL"]
    with zipfile.ZipFile(folder / "gerber.zip") as source:
        need(len(source.namelist()) == len(set(source.namelist())) and
             {s for s in source.namelist() if s.endswith(".DRL")} ==
             {"Drill_PTH_Through.DRL", "Drill_PTH_Through_Via.DRL"}, "Unknown drill export")
        with zipfile.ZipFile(folder / "fabrication.zip", "x", compression=zipfile.ZIP_DEFLATED) as out:
            for name in names:
                out.writestr(name, source.read(name))


@contextmanager
def editor(client, manifest, ids, report, stage):
    path = manifest.as_posix()
    opened = client.call("open-" + stage, ["open", "--path", path, "--headless", "true"])
    session = opened["sessionId"]
    log = {"stage": stage, "closed": False}
    report["sessions"].append(log)
    try:
        need(opened["headless"] is True and Path(opened["path"]).resolve() == manifest, "Wrong editor project")
        client.wait(session, path)
        doctor = client.call("doctor", ["doctor"])
        mode = client.call("mode", ["mode", "query"])["mode"]
        need(doctor["versionMatch"] is True and doctor["bridgeVersion"] == report["cli_version"]
             and mode in ("HALF_OFFLINE", "OFFLINE"), "Unsupported JLCEDA version/mode")
        report["mode"] = mode
        # Observed JLCEDA 4.1.126 Windows local folder identity; fail closed on other conventions.
        uuid = hashlib.sha256(str(manifest.parent).encode()).hexdigest()

        def run(name, *, operation=SCRIPT, **args):
            return client.invoke(name, session, code_file=operation,
                                 args={**ids, "path": path, "projectId": uuid, **args})
        yield run
    finally:
        client.call("close-" + stage, ["session", "close", "--session", session, "--destroy", "true"])
        log["closed"] = True


def schematic(result, plan):
    need(result["passed"] is True and result["drc"] == [], "Schematic DRC failed")
    return verify_export(result["netlist"], plan)


def board_readback(result, path, plan, parts, folder, name):
    rb = result["readback"]
    export_files(folder, result, pcb=True)
    netlist = read_json(folder / "netlist.enet")
    need(verify_export(netlist, plan, pcb=True) == parts, "PCB and schematic identities differ")
    check_tables(folder, parts, rb["components"])
    write_json(folder.parent / (name + "-editor.json"), rb)
    expansion = plan["recipe"] == "devkitc-lm75b-v1"
    if not expansion:
        rb["reopen_profile"] = "mixed-4.1.126-pad-stubs"
    native = decode_native(path)
    summary = native_consistency(native, rb, netlist, expansion=expansion)
    records = document(path, "PCB", native["pcb_uuid"])
    for c in rb["components"]:
        need(c["unique"] == parts[c["designator"]]["Unique ID"] and
             c["locked"] is records["COMPONENT", c["id"]]["locked"], "Placement lock or component ID mismatch")
    write_json(folder.parent / (name + "-readback.json"), rb)
    return summary


def pcb_checks(output, path, *, expansion=False):
    release = output / "pcb/release"
    if not expansion or not (release / "fabrication.zip").exists():
        fabrication(release)
    manifest = {"pcb_test_version": "0.1", "profile": "devkit-lm75b-4.1.126" if expansion else "mixed-controller-4.1.126", "files": []}
    for role, f in {"pcb_native": path, "pcb_readback": output / "pcb/final-readback.json",
                    "pcb_netlist": release / "netlist.enet", "fabrication": release / "fabrication.zip",
                    "gerber": release / "gerber.zip"}.items():
        manifest["files"].append({"role": role, "path": f.relative_to(output).as_posix(), "sha256": sha(f)})
    write_json(output / "pcb-test-manifest.json", manifest)
    return test_pcb(manifest, output, output / "pcb-check")


def revise(baseline, candidate, source, executable, output, *, pcb=False):
    before, after, changes = revision_plans(baseline, candidate, pcb=pcb)
    source = Path(source).resolve(strict=True)
    root, output = source.parent, Path(output).resolve()
    need(source.suffix == ".eprj3" and list(root.glob("*.eprj3")) == [source], "Expected one folder project")
    need(not output.is_relative_to(root), "Output cannot be inside the source project")
    original = tree_hashes(root)
    check_files(source, original)
    ids = project_ids(source)
    sch = document(root / SCH, "SCH_PAGE", ids["pageId"])
    board = document(root / PCB, "PCB", ids["pcbId"])
    expansion = "expansion" in candidate
    if expansion:
        from .devkit_board import address_patch, check_preview_tools, sheet_identity
        sheet_identity(sch, before)
        if pcb:
            check_preview_tools()
        patch = address_patch(board, before) if pcb else None
    else:
        patch = route_plan(board) if pcb else None
    output.mkdir(parents=True, exist_ok=False)
    report = {"revision_version": "0.1", "status": "running", "sessions": [], "documents": ids,
              "cli_version": before["tested_cli"], "source_sha256": original, "checks": {},
              "pcb": "stale", "firmware": "rebuild_required" if candidate["workflow"]["generate_firmware"] else "not_requested",
              "simulation": "not_run", "user": "pending", "production": "blocked", "physical": "not_run"}
    checks = report["checks"]
    project = output / "project"
    manifest = project / source.name
    try:
        for name, value in (("baseline", baseline), ("input", candidate), ("change-report", changes),
                            ("plan", after), ("route-plan", patch)):
            if value is not None:
                write_json(output / (name + ".json"), value)
        for name in original:
            target = project / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target)
        need(tree_hashes(project) == original, "Working copy differs from original")
        client = Client(executable, output / "evidence")
        with editor(client, manifest, ids, report, "baseline") as run:
            read = run("before-sch")
            parts = schematic(read, before)
            export_files(output / "before", read)
            check_tables(output / "before", parts)
            edits = schematic_edits(sch, read["pins"], before, after)
            report["edits"] = edits
            old = run("before-pcb", board=True)
            checks["baseline_pcb"] = board_readback(old, project / PCB, before, parts, output / "pcb/before", "before")
            need(tree_hashes(project) == original, "Read-only preflight changed the working copy")
            checks["baseline"] = "passed"
            applied = run("edit-sch", edits=edits)
            need(schematic(applied, after) == parts, "Schematic edit changed component identity")
        expected_texts = check_schematic(sch, document(project / SCH, "SCH_PAGE", ids["pageId"]), edits)
        report["retained_texts"] = expected_texts
        need(sha(project / PCB) == original[PCB], "Schematic change unexpectedly modified PCB")
        checks["saved_schematic"] = "passed"
        if patch:
            with editor(client, manifest, ids, report, "pcb") as run:
                need(schematic(run("confirm-sch"), after) == parts, "ECO source differs")
                eco = run("eco", board=True, importChanges=True)
                report["eco_drc_before_route"] = eco["drc"]
                need(all(dict(eco["pads"])[pin] == net for pin, net in after["pin_nets"].items()),
                     "Imported U1 pads differ from revised schematic")
                routed = run("route", board=True, patch=patch)
                drc = routed["drc"]
                need(drc["state"] == "passed" and not drc["failedItems"] and not drc["totalCount"]
                     and not drc["violations"], "Local route failed PCB DRC")
            u1 = next(c["id"] for c in old["readback"]["components"] if c["designator"] == "U1")
            report["copper_delta"] = check_pcb(board, document(project / PCB, "PCB", ids["pcbId"]), patch, u1, expansion=expansion)
            checks["pcb_routed_drc"] = "passed"
        check_manifest(source, manifest, ids, pcb)
        saved = tree_hashes(project)
        changed = {source.name, SCH} | ({PCB} if pcb else set())
        need(saved.keys() == original.keys() and {k for k in saved if saved[k] != original[k]} == changed,
             "Unexpected project files changed")
        for kind, path in (("schematic", SCH), ("pcb", PCB)):
            result = client.call("format-" + kind, ["format", "validate", "--file", (project / path).as_posix(),
                                                    "--max-problems", "20"])
            need(result["ok"] is True and result["summary"]["error"] == 0, "Invalid stored " + kind)
            checks[kind + "_format"] = result["summary"]
        with editor(client, manifest, ids, report, "verify") as run:
            final = run("reopened-sch", export=True)
            need(schematic(final, after) == parts, "Reopened component identity differs")
            export_files(output / "exports", final)
            need(verify_export(read_json(output / "exports/netlist.enet"), after) == parts, "Saved netlist differs")
            check_tables(output / "exports", parts)
            need(sha(output / "before/bom.csv") == sha(output / "exports/bom.csv"), "Schematic BOM changed")
            texts = expected_texts + [{**t, "content": edits["caption"]["to"]}
                                      for t in read["texts"] if t["id"] == edits["caption"]["id"]]
            need(sorted(texts, key=lambda x: x["id"]) == sorted(final["texts"], key=lambda x: x["id"]),
                 "Reopened schematic annotations differ")
            checks["reopened_schematic"] = "passed"
            if patch:
                new = run("reopened-pcb", board=True, export=True)
                release = output / "pcb/release"
                checks["reopened_pcb"] = board_readback(new, project / PCB, after, parts, release, "final")
                for name in ("bom.tsv", "placement.tsv"):
                    need(sha(release / name) == sha(output / "pcb/before" / name), "PCB export changed: " + name)
                for key in ("rules", "stackup"):
                    need(old["readback"][key] == new["readback"][key], "Changed PCB " + key)
        need(tree_hashes(project) == saved, "Read-only verification modified the project")
        if patch:
            checks["cam"] = pcb_checks(output, project / PCB, expansion=expansion)["cam_connectivity"]
            report["pcb"] = "local_checks_passed"
        report.update(status="board_revised" if pcb else "schematic_revised_pcb_stale",
                      manifest=manifest.name, project_sha256=saved, calls=client.counter, parts=parts)
        return report
    except Exception as error:
        report.update(status="failed", error=str(error))
        raise EdaError(str(error)) from error
    finally:
        unchanged = tree_hashes(root) == original
        checks["original_unchanged"] = unchanged
        if not unchanged:
            report.update(status="failed", error="Source project changed during revision")
        write_json(output / "revision-report.json", report)
        need(unchanged, "Source project changed during revision")
