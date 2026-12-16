"""Only the reviewed single-board LM75B and translated one-up controller proposals."""

import csv
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from .assembly_cam import path_data
from .circuit_basis import EXPANSION
from .production import check, inspect_candidate, need, read_json, sha

# Historical proposals include the exact question text, locks, drawing and file roles.
# Anchor only the archived basis; recompute the new proposal from its actual files.
BASELINES = {
    True: (
        "88d4494f08e9bf17a8eed24a02b6163fa4153de0b4d87d88019e589ad1a34faf",
        "mixed-r02-carrier-engineering-review",
    ),
    False: ("9b7acd8b833dc5005b3a42df81589b3e43e56c60e61121c0eaf9a173b30b37f8", "kit-lm75b-49-single"),
}


def proposal_contract(review, panel, root):
    baseline, revision = BASELINES[panel]
    old = review["baseline"]["candidate"]
    current = review["candidate"]

    def layout(c):
        return {r["id"]: (r["role"], r["name"]) for r in c["files"]}

    need(
        review["baseline"]["candidate_sha256"] == baseline
        and current["revision"] == revision
        and layout(old) == layout(current)
        and all(old[key] == current[key] for key in ("issues", "part_locks", "coordinate_frame")),
        "Unsupported assembly baseline, revision, file roles, locks or engineering questions",
    )
    # Production comparison normalizes rotations modulo one turn. These two JLCEDA
    # recipes require literal canonical angles in the files supplied to assembly.
    for entry in current["files"]:
        if entry["role"] not in ("cpl_smd", "cpl_tht"):
            continue
        with (root / entry["path"]).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, strict=True):
                need(
                    row["Rotation"] in ("0", "90", "180", "270"),
                    "Noncanonical review rotation: " + row["Designator"],
                )


def carrier(fabrication, cpl, actual, candidate, baseline, review_dir):
    plan = read_json(actual["carrier_plan"])
    original = {r["id"]: review_dir / r["path"] for r in baseline["files"]}
    old = read_json(original["carrier_plan"])
    old["source_fabrication_sha256"] = sha(fabrication)
    need(
        old == plan
        and plan["translation_mm"] == candidate["coordinate_frame"]["translation_mm"] == [14.6, 39.94]
        and plan["status"] == "proposed_engineering_review_only"
        and plan["factory_approval"] == "not_run"
        and sha(original["carrier_drawing"]) == sha(actual["carrier_drawing"]),
        "Unreviewed carrier plan, product, drawing or transform",
    )
    script = (
        Path(__file__).resolve().parents[1]
        / "examples/behavior/mixed-controller/manufacturing/prepare_panel.py"
    )
    spec = importlib.util.spec_from_file_location("assembly_carrier", script)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    with TemporaryDirectory(prefix="assembly-panel-") as directory:
        root = Path(directory)
        release = root / "pcb/release"
        release.mkdir(parents=True)
        (release / "fabrication.zip").write_bytes(fabrication.read_bytes())
        (release / "placement-utf8.tsv").write_bytes(cpl.read_bytes().decode("utf-16").encode("utf-8"))
        rebuilt = root / "carrier"
        verified = adapter.build(root, plan, rebuilt)
        expected = {p.name: p for p in (rebuilt / "review-cam").iterdir()}
        fab = {r["name"]: actual[r["id"]] for r in candidate["files"] if r["role"] == "fabrication"}
        need(len(fab) == len(expected) == 10 and fab.keys() == expected.keys(), "Unreviewed carrier files")
        for name, path in expected.items():
            need(
                path.read_text(encoding="utf-8") == fab[name].read_text(encoding="utf-8"),
                "Carrier CAM differs from regenerated product: " + name,
            )
    return {
        "panel_mm": plan["panel_mm"],
        "tooling_holes_mm": plan["tooling_holes_mm"],
        "fiducials_mm": plan["fiducials_mm"],
        "tabs": verified["tabs"],
        "outline_path": path_data(adapter.geometry(plan)["material"]),
        "pth": verified["preserved_pth_holes"],
        "cam_files": len(fab),
        "panel_drc": "not_run",
    }


def review_inputs(review_path, report_path, project, basis, files, bom, cpl, ipc, pcb_report):
    root = review_path.parent
    review = read_json(review_path)
    checked = check(review, root)
    need(checked == read_json(report_path), "Production report does not match reconstructed review")
    c = review["candidate"]
    panel = basis["profile"] != EXPANSION
    need(
        c["purpose"] == "actual"
        and c["stage"] == "engineering_review"
        and c["scope"] == {"assembly": True, "panel": panel, "programming": False}
        and review["baseline"]
        and not review["evidence"]
        and not checked["accepted_checks"]
        and all(
            q["status"] == "open" and q["candidate_sha256"] == checked["candidate_sha256"]
            for q in review["checks"]
        ),
        "Only pending engineering proposals with baseline and no external replies are supported",
    )
    need(
        (project, c["project_id"])
        == (("mixed_ctrl", "mixed_controller") if panel else ("kit_temp", "kit_temp")),
        "Unsupported project or proposal pair",
    )
    need(
        {r["id"] for r in c["issues"]} == {("D" if panel else "K") + f"{i:02}" for i in range(1, 5)}
        and all(r["required_origin"] == "factory" for r in c["issues"]),
        "Missing factory question",
    )
    proposal_contract(review, panel, root)
    inspected = inspect_candidate(c, root)
    actual = inspected["files"]
    frame = dict(c["coordinate_frame"], panel=panel)
    if panel:
        need(
            len(actual) == 15 and {"carrier_plan", "carrier_drawing"} <= actual.keys(),
            "Incomplete panel proposal",
        )
        frame.update(carrier(files["fabrication"], cpl, actual, c, review["baseline"]["candidate"], root))
    else:
        expected = {
            "board": files["pcb_native"],
            "native_bom": bom,
            "native_cpl": cpl,
            "fab": files["fabrication"],
            "ipc": ipc,
        }
        need(
            len(actual) == 9
            and frame["translation_mm"] == [0, 0]
            and {r["id"] for r in c["files"] if r["role"] == "fabrication"} == {"fab"}
            and all(sha(actual[k]) == sha(v) for k, v in expected.items())
            and read_json(actual["validation"]) == pcb_report,
            "Single-board review differs from PCB, CAM, IPC or native exports",
        )
    return checked, inspected, frame
