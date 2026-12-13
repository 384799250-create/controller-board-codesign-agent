"""Offline cross-check. Read ngspice traces, never substitute them for physical observations."""

import argparse
import json
import sys
from math import isclose
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from codesign_agent import bench_archive, scope_archive, workflow_scope
from codesign_agent.production import need, read_json, write_json
from codesign_agent.workflow import Store

BASE = ROOT / "examples/behavior"
inputs = run_path(str(BASE / "pcb-bench/prepare.py"))["inputs"]


def compare(row, report):
    old = row["metrics"]
    new = report["metrics"]
    pairs = []
    if row["kind"] == "rail":
        pairs = [
            (new["VDD33"]["min_v"], old["min_rail_v"]),
            (new["VDD33"]["drop_from_first_mv"], old["droop_mv"]),
        ]
    if row["kind"] == "bus":
        for net in ("SCL", "SDA"):
            for name in ("rise_ns", "fall_ns"):
                # The earlier checker measured the first edge, now we retain
                # the slowest. These AC fixtures have at most 2 rising edges.
                item = new[net][name]
                previous = old[net.lower()][name]
                need(
                    item["value"] >= previous - 1e-6 and abs(item["value"] - previous) < 0.1,
                    "Unexpected discrepancy between bus edges: " + row["id"],
                )
            pairs.append((new[net]["min_v"], old[net.lower()]["vol_v"]))
        pairs.extend((new["SCL"][key]["value"], old["scl"][key]) for key in ("high_us", "low_us"))
    if row["kind"] == "start":
        pairs = [(new["EN"][k], old[k]) for k in ("stable_s", "en_at_stable_v", "guaranteed_low_us")]
    if row["kind"] == "reset":
        low = new["EN"]["low_us"]
        pairs = [
            (new["EN"]["min_en_v"], old["min_en_v"]),
            (low["value"] if low else 0, old["guaranteed_low_us"]),
        ]
    need(
        pairs and all(isclose(a, b, abs_tol=1e-8) for a, b in pairs),
        "Different measured values: " + row["id"],
    )
    need(
        report["sampling"]["samples"] == row["samples"]
        and report["screening"] == ("review" if row["flags"] else "within_window")
        and report["observation"] == "reference_only"
        and report["physical_acceptance"] == "pending",
        "Unexpected screening or scope: " + row["id"],
    )


def run(tag, output, store=None, revision=None):
    output.mkdir(parents=True, exist_ok=False)
    plan = bench_archive.prepare(*inputs(tag), output / "plan")
    study = ROOT / "artifacts/behavior/2026-12-13-pcb-electrical" / tag
    old = read_json(study / "circuit-report.json")
    records = []
    paths = []
    for row in old["cases"]:
        key = row["id"]
        path = output / "captures" / key
        created = scope_archive.replay(plan, study, key, path)
        report = scope_archive.verify(plan, path)
        need(report == created, "Waveform changed on replay")
        compare(row, report)
        paths.append(path)
        records.append(dict(case=key, **scope_archive.receipt(report)))
    result = {
        "board": tag,
        "samples": sum(r["samples"] for r in records),
        "review": [r["case"] for r in records if r["screening"] == "review"],
        "captures": len(records),
        "instrument": 0,
        "approvals": "none",
    }
    if store:
        state = workflow_scope.import_captures(store, paths, revision)
        result["revision"] = state["revision"]
        result["stages"] = {s["id"]: s["status"] for s in state["stages"]}
    write_json(output / "summary.json", dict(**result, records=records))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=["kit", "en"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workflow", type=Path)
    parser.add_argument("--base-revision", type=int)
    args = parser.parse_args()
    if bool(args.workflow) != (args.base_revision is not None):
        parser.error("Use --workflow together with --base-revision")
    result = run(
        args.board, args.output, Store(args.workflow) if args.workflow else None, args.base_revision
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
