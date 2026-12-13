"""Bind a local transient study to saved JLCEDA copper, actual parts and a validated design."""

from pathlib import Path

from . import pcb_test
from .native_revision import reviewed_controller_plan, verify_export
from .planner import build_plan
from .production import need, read_json, sha
from .spec import validate

# Exact approved library strings. Do not interpret arbitrary SPICE suffixes/expressions.
VALUES = {
    "C15850": ("10uF", "±10%", "X5R", 10e-6),
    "C14663": ("100nF", "±10%", "X7R", 100e-9),
    "C15849": ("1uF", "±10%", "X5R", 1e-6),
    "C25804": ("10kΩ", "±1%", None, 10000),
    "C23162": ("4.7kΩ", "±1%", None, 4700),
}
EXPANSION = "devkit-lm75b-4.1.126"


def population(export, plan):
    ids = verify_export(export, plan, pcb=True)
    parts = {}
    for c in export["components"].values():
        p = c["props"]
        ref = p["Designator"]
        lcsc = p["Supplier Part"]
        row = parts[ref] = {
            "mpn": p["Manufacturer Part"],
            "lcsc": lcsc,
            "device": ids[ref]["Device"],
            "footprint": ids[ref]["Footprint"],
            "pads": {k: v["net"] for k, v in c["pinInfoMap"].items() if v["net"]},
        }
        if ref.startswith(("C", "R")):
            value, tolerance, dielectric, si = VALUES[lcsc]
            need(
                p["Value"] == value
                and p["Tolerance"] == tolerance
                and (not dielectric or p["Temperature Coefficient"] == dielectric),
                "Unreviewed value, tolerance or dielectric: " + ref,
            )
            row.update(value=value, nominal_si=si, tolerance_pct=int(tolerance[1:-1]))
            if dielectric:
                row["dielectric"] = dielectric
    return dict(sorted(parts.items()))


def inputs(manifest_path, design_path, destination):
    """Always re-run the independent PCB/CAM checks; never rely on a previous report."""
    return derive_basis(manifest_path, design_path, destination=destination)


def derive_basis(manifest_path, design_path, *, destination=None, recorded=None):
    """Use a prior board result only for a read-only view, never for a new study."""
    need((recorded is None) != (destination is None), "Choose a fresh CAM run or a stored PCB record")
    manifest_path, design_path = Path(manifest_path).resolve(), Path(design_path).resolve()
    identity = {"design_sha256": sha(design_path), "manifest_sha256": sha(manifest_path)}
    spec, manifest = read_json(design_path), read_json(manifest_path)
    need(
        validate(spec)["status"] == "spec_checks_passed" and spec["project"]["purpose"] == "design",
        "Invalid or synthetic circuit design",
    )
    kit = manifest["profile"] == EXPANSION
    need(kit == ("expansion" in spec), "Different design and PCB profiles")
    plan = build_plan(spec) if kit else reviewed_controller_plan(spec)
    paths = {f["role"]: (manifest_path.parent / f["path"]).resolve() for f in manifest["files"]}
    if recorded is None:
        board = pcb_test.run(manifest, manifest_path.parent, destination)
    else:
        board = recorded
        native = pcb_test.decode_native(paths["pcb_native"])
        current = pcb_test.native_consistency(
            native, read_json(paths["pcb_readback"]), read_json(paths["pcb_netlist"]), expansion=kit
        )
        need(
            manifest["pcb_test_version"] == "0.1" and manifest["profile"] == board["profile"]
            and board["pcb_uuid"] == native["pcb_uuid"]
            and board["native_consistency"] == current
            and board["status"] == "pcb_connectivity_checks_passed"
            and board["cam_connectivity"]["status"] == "passed"
            and board["source_files_sha256"] == {f["role"]: f["sha256"] for f in manifest["files"]},
            "Stored PCB differs from actual bench inputs",
        )
    parts = population(read_json(paths["pcb_netlist"]), plan)
    facts = {f["id"]: f["value"] for f in spec["facts"] if f["status"] == "confirmed"}
    (rail,) = spec["rails"]
    supply = facts[rail["voltage_fact"]]
    need(supply == {"min_v": 3.2, "max_v": 3.4}, "Review supply range before circuit analysis")
    capacity = facts[rail["capacity_ma_fact"]]
    need(capacity == (3 if kit else 600), "Unreviewed supply allocation")
    basis = {
        **identity,
        "profile": manifest["profile"],
        "pcb_uuid": board["pcb_uuid"],
        "source_files_sha256": board["source_files_sha256"],
        "parts": parts,
        "nets": board["native_consistency"]["networks"],
        "rail_v": supply,
        "allocation_ma": capacity,
    }
    if kit:
        bus = plan["i2c"]
        need(
            bus["frequency_hz"] == 100000
            and bus["line_pf"] == 150
            and bus["address"] == board["cam_connectivity"]["address_7bit"],
            "Unreviewed I2C bus",
        )
        basis.update(
            i2c=bus,
            cable_mm=facts["cable_mm"],
            kit=facts["kit_model"],
            revision=facts["board_revision"],
            harness=facts["harness"],
        )
    else:
        need(facts["controller_ma"] == 500, "Review controller budget")
        basis.update(controller_ma=facts["controller_ma"])
    need(
        sha(design_path) == identity["design_sha256"]
        and sha(manifest_path) == identity["manifest_sha256"]
        and all(sha(p) == basis["source_files_sha256"][k] for k, p in paths.items()),
        "Analysis input changed during inspection",
    )
    return basis
