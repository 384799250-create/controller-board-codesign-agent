"""Recheck one of the two JLCEDA exports and its actual engineering proposal."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from codesign_agent import assembly, assembly_archive, workflow_assembly
from codesign_agent.workflow import Store


def inputs(tag):
    name = {"kit": "devkit-temperature", "en": "native-revision"}[tag]
    project = ROOT / "examples/behavior" / name / "ready/project"
    proof = ROOT / "artifacts/behavior" / ("2026-12-13-" + name)
    review = proof / "manufacturing/review"
    if tag == "en":
        manifest = project / "board-test/pcb-test-manifest.json"
        bom = project / "hardware/bom-native.tsv"
        ipc = proof / "pcb/release/ipc356.ipc"
    else:
        manifest = project / "hardware/pcb-test-manifest.json"
        bom = project / "hardware/pcb/release/bom.tsv"
        ipc = bom.parent / "ipc356.ipc"
    return (
        manifest,
        project / "design.json",
        ipc,
        bom,
        bom.parent / "placement.tsv",
        review / "review.json",
        review / "production-report.json",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=("kit", "en"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workflow", type=Path)
    parser.add_argument("--base-revision", type=int)
    args = parser.parse_args()
    if bool(args.workflow) != (args.base_revision is not None):
        parser.error("Use --workflow together with --base-revision")
    result = assembly.receipt(assembly_archive.prepare(*inputs(args.board), args.output))
    if args.workflow:
        state = workflow_assembly.import_assembly(Store(args.workflow), args.output, args.base_revision)
        result["revision"] = state["revision"]
        result["stages"] = {s["id"]: s["status"] for s in state["stages"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
