"""JLCEDA assembly reconciliation. A repeatable local inspection, never a production decision."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import bench, circuit_basis, devkit_probe, pcb_test
from .assembly_parts import MIL, ROUNDING, reconcile
from .production import dump, need, read_json, sha

SCHEMA = "jlc-assembly-v1"


def inspect(manifest, design, ipc, bom, cpl, review, production):
    from . import assembly_cam, assembly_delta, assembly_review

    inventory = read_json(manifest)
    project = read_json(design)["project"]["id"]
    files = {f["role"]: manifest.parent / f["path"] for f in inventory["files"]}
    with TemporaryDirectory(prefix="assembly-check-") as tmp:
        folder = Path(tmp) / "pcb"
        basis = circuit_basis.inputs(manifest, design, folder)
        board = read_json(folder / "pcb-test-report.json")
    native = pcb_test.decode_native(files["pcb_native"])
    summary, links = devkit_probe.audit(native, files["gerber"], ipc)
    geo = bench.geometry(native, summary, links)
    sites = {p["uid"]: p for p in geo["points"]}
    checked, actual, frame = assembly_review.review_inputs(
        review, production, project, basis, files, bom, cpl, ipc, board
    )
    parts = reconcile(native, read_json(files["pcb_netlist"]), bom, cpl, actual, frame)
    stats, pads, view = assembly_cam.openings(assembly_cam.load(files), files["pcb_native"], native, sites)
    need(
        len(pads) == summary["ipc_pads"] and len(parts) == checked["parts"] == checked["placements"],
        "Missing or extra assembled items",
    )
    frame["bounds_mm"] = [round(i * MIL, 6) for i in geo["bounds"]]
    comparison = assembly_delta.compare(review, files["pcb_native"], native, frame, pads, checked)
    stats.update(
        parts=len(parts),
        smd=sum(v["group"] == "smd" for v in parts.values()),
        tht=sum(v["group"] == "tht" for v in parts.values()),
        bom_groups=len({v["lcsc"] for v in parts.values()}),
        max_cpl_error_mm=max(
            abs(v) for row in parts.values() for v in row["mid_error_mm"] + row["pin1_error_mm"]
        ),
    )
    inputs = {
        k: sha(path)
        for k, path in {
            "ipc": ipc,
            "native_bom": bom,
            "native_cpl": cpl,
            "review": review,
            "production": production,
        }.items()
    }
    report = {
        "schema": SCHEMA,
        "project": project,
        "basis": basis,
        "inputs": inputs,
        "frame": frame,
        "review": checked,
        "stats": stats,
        "parts": parts,
        "pads": pads,
        "artwork": view,
        "comparison": comparison,
        "bounds": {
            "contour_mm": assembly_cam.BOUND,
            "cpl_axis_mm": ROUNDING,
            "overhang_reporting_mm2": assembly_cam.NOISE_AREA,
        },
        "status": "local_comparison_complete",
        "process_review": "required",
        "factory_approval": "not_verified",
        "physical": "not_run",
        "manufacturing_release": False,
    }
    return dict(report, assembly_sha256=sha256(dump(report)).hexdigest())


def receipt(report):
    stats = report["stats"]
    return {
        "status": report["status"],
        "pcb_uuid": report["basis"]["pcb_uuid"],
        "assembly_sha256": report["assembly_sha256"],
        "candidate_sha256": report["review"]["candidate_sha256"],
        **{k: stats[k] for k in ("parts", "smd", "tht", "pads", "top_paste", "custom_paste")},
        "paste_beyond_mask": len(stats["overhangs"]["mask"]),
        "paste_beyond_copper": len(stats["overhangs"]["copper"]),
        "indistinguishable_silk": report["comparison"]["indistinguishable_silk"],
        "changed_contacts": report["comparison"]["changed"],
        "production_blockers": len(report["review"]["blockers"]),
        "process_review": "required",
        "manufacturing_release": False,
        "physical": "not_run",
    }
