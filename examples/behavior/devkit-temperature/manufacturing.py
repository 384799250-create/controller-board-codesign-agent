"""Prepare the two real single-board engineering reviews. No supplier interaction."""

import argparse
import csv
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from codesign_agent.artwork import copper, drills, mask_geometry
from codesign_agent.devkit_cam import layers
from codesign_agent.devkit_firmware import PCB_INPUTS, verify_hardware
from codesign_agent.production import need, prepare, read_json, sha, write_json

QUESTIONS = [
    ("K01", "确认 R1/R2 四个钢网开口超出阻焊和铜的原因、印刷及补偿；复核最小丝印到阻焊间距约 0.052 mm。"),
    ("K02", "核实 1.10002 mm 排针孔的成品孔公差与方针对角、0.3048 mm 过孔工艺和阻焊覆盖。"),
    ("K03", "22.86 × 21.59 mm 单板是否需拼板、工艺边、MARK 及分板留量？若需要，另做载框并重算坐标。"),
    (
        "K04",
        "确认 SO8 供料方向、贴片 1 脚与排针方焊盘 1 脚；4 SMD 与 1 THT 是否分开装配，复核在线可供与可贴性。",
    ),
]


def tables(release, dest, plan):
    def read(name):
        with (release / name).open(encoding="utf-16", newline="") as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    def write(name, columns, rows):
        with (dest / name).open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            writer.writerows(rows)

    picked = {p["designator"]: p for p in plan["parts"]}
    locks, bom, footprints = [], [], {}
    for row in read("bom.tsv"):
        refs = row["Designator"].split(",")
        mpn, code, foot = row["Manufacturer Part"], row["Supplier Part"], row["Footprint"]
        for ref in refs:
            part = picked[ref]
            need(
                ref not in footprints
                and code == part["lcsc_id"]
                and mpn == part["expected"]["manufacturer_part"],
                "BOM substitution: " + ref,
            )
            footprints[ref] = foot
            locks.append(dict(designator=ref, model=mpn, code=code))
        bom.append([mpn, row["Designator"], foot, code])
    need(len(bom) == 4 and footprints.keys() == picked.keys(), "Incomplete grouped BOM")
    write("jlc-bom.csv", ["Comment", "Designator", "Footprint", "嘉立创元件编号"], bom)
    groups = {"smd": [], "tht": []}
    for row in read("placement.tsv"):
        ref = row["Designator"]
        need(
            row["Layer"] == "T"
            and row["Footprint"] == footprints.pop(ref)
            and row["Device"] == picked[ref]["expected"]["name"]
            and row["SMD"] == ("No" if ref == "J1" else "Yes")
            and int(row["Pins"]) == len(picked[ref]["expected"]["pins"]),
            "Wrong placement group: " + ref,
        )
        groups["tht" if ref == "J1" else "smd"].append(
            [ref, row["Mid X"].removesuffix("mm"), row["Mid Y"].removesuffix("mm"), "Top", row["Rotation"]]
        )
    need(not footprints, "Missing placement")
    for group, rows in groups.items():
        write("jlc-" + group + ".csv", ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], rows)
    return locks


def proposal(hw, output, previous=None):
    spec = read_json(hw / "input.json")
    plan, _, _ = verify_hardware(spec, hw, recalculate=True)
    release = hw / "pcb/release"
    with tempfile.TemporaryDirectory(prefix="kit-cpl-") as tmp:
        dest = Path(tmp)
        locks = tables(release, dest, plan)
        candidate = {
            "candidate_version": "0.1",
            "purpose": "actual",
            "project_id": spec["project"]["id"],
            "revision": f"kit-lm75b-{plan['i2c']['address']:02x}-single",
            "stage": "engineering_review",
            "scope": {"assembly": True, "panel": False, "programming": False},
            "coordinate_frame": {"unit": "mm", "view": "top", "translation_mm": [0, 0]},
            "part_locks": locks,
            "files": [],
            "issues": []
            if previous
            else [dict(id=i, question=q, required_origin="factory") for i, q in QUESTIONS],
        }
        for key, role, path in [
            ("fab", "fabrication", release / "fabrication.zip"),
            ("bom", "bom", dest / "jlc-bom.csv"),
            ("smd", "cpl_smd", dest / "jlc-smd.csv"),
            ("tht", "cpl_tht", dest / "jlc-tht.csv"),
            ("native_bom", "additional", release / "bom.tsv"),
            ("native_cpl", "additional", release / "placement.tsv"),
            ("ipc", "additional", release / "ipc356.ipc"),
            ("board", "additional", hw / PCB_INPUTS["pcb_native"]),
            ("validation", "additional", hw / "pcb-check/pcb-test-report.json"),
        ]:
            candidate["files"].append(
                dict(id=key, role=role, name=path.name, path=str(path.resolve()), sha256=sha(path))
            )
        report = prepare(candidate, hw, output, previous)
    need(
        report["status"] == "blocked"
        and report["parts"] == report["placements"] == 5
        and not report["accepted_checks"]
        and {row["id"] for row in report["blockers"]} >= {"issue_" + i for i, _ in QUESTIONS},
        "Missing engineering questions",
    )
    return report


def compare(old, new):
    first, last = [layers({k: hw / v for k, v in PCB_INPUTS.items()})[0] for hw in (old, new)]
    changes = {}
    for name in sorted(first):
        a, b = first[name], last[name]
        diff = {
            "before_sha256": hashlib.sha256(a.encode()).hexdigest(),
            "after_sha256": hashlib.sha256(b.encode()).hexdigest(),
        }
        if name.endswith(".DRL"):
            x, y = sorted(drills(a, plated=True)), sorted(drills(b, plated=True))
            need(x == y, "Drilling changed")
            diff["identical_holes"] = len(x)
        else:
            if name.endswith((".GTS", ".GBS")):
                x, y = mask_geometry(a)[0], mask_geometry(b)[0]
            else:
                x, y = copper(a), copper(b)
            delta = x.symmetric_difference(y)
            diff["delta_mm2"] = round(delta.area, 9)
            if delta.area > 1e-7:
                diff["bounds_mm"] = [round(i, 6) for i in delta.bounds]
        changes[name] = diff
    changed = [key for key, v in changes.items() if "bounds_mm" in v]
    need(
        changed == ["Gerber_TopLayer.GTL"] and 0.489 < changes[changed[0]]["delta_mm2"] < 0.490,
        "Unreviewed layer change",
    )
    same = {
        n: sha(old / "pcb/release" / n) == sha(new / "pcb/release" / n) for n in ("bom.tsv", "placement.tsv")
    }
    need(all(same.values()), "Native purchase or placement data changed")
    return {
        "files": changes,
        "changed_layers": changed,
        "unchanged_bytes": same,
        "threshold_mm2": 1e-7,
        "approval_reused": False,
        "scope": "Single-board nominal geometry in mm. Not a factory or physical test.",
    }


def make(old, new, output):
    need(
        not output.exists() and not any(output.resolve().is_relative_to(d.resolve()) for d in (old, new)),
        "New output directory outside both originals required",
    )
    before = proposal(old, output / "baseline")
    after = proposal(new, output / "review", output / "baseline/review.json")
    diff = after["change_comparison"]
    need(
        diff["baseline_sha256"] == before["candidate_sha256"]
        and not diff["prior_approvals_reusable"]
        and not diff["semantic_bom_cpl_changed"]
        and not diff["declared_frame_changed"],
        "Wrong revision linkage",
    )
    delta = compare(old, new)
    write_json(output / "cam-delta.json", delta)
    return {
        "status": after["status"],
        "items": after["parts"],
        "open": len(after["blockers"]),
        "changed": delta["changed_layers"],
        "delta_mm2": delta["files"]["Gerber_TopLayer.GTL"]["delta_mm2"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("before", "after", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    print(make(args.before, args.after, args.output))
