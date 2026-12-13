"""Prepare one real PCB inspection package; optionally attach it to the active workflow."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from codesign_agent.bench_archive import prepare, receipt
from codesign_agent.workflow import Store
from codesign_agent.workflow_bench import import_plan


def inputs(tag):
    base = ROOT / "examples/behavior"
    if tag == "en":
        project = base / "native-revision/ready/project"
        manifest = project / "board-test/pcb-test-manifest.json"
        ipc = ROOT / "artifacts/behavior/2026-12-13-native-revision/pcb/release/ipc356.ipc"
        elf = project / "firmware.elf"
    else:
        project = base / "devkit-temperature/ready/project"
        manifest = project / "hardware/pcb-test-manifest.json"
        ipc = project / "hardware/pcb/release/ipc356.ipc"
        elf = project / "build-proof/compiled/firmware.elf"
    return manifest, project / "design.json", ipc, project / "firmware-merged.bin", elf


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=("kit", "en"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workflow", type=Path)
    parser.add_argument("--base-revision", type=int)
    args = parser.parse_args()
    if bool(args.workflow) != (args.base_revision is not None):
        parser.error("Use --workflow together with --base-revision")
    result = receipt(prepare(*inputs(args.board), args.output))
    if args.workflow:
        state = import_plan(Store(args.workflow), args.output, args.base_revision)
        result["revision"] = state["revision"]
        result["stages"] = {s["id"]: s["status"] for s in state["stages"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
