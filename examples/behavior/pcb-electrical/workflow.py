"""Rebuild one real project history, then import its matching PCB inputs and simulated RC traces."""

import argparse
import json
import sys
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from codesign_agent.production import need
from codesign_agent.workflow import Store
from codesign_agent.workflow_circuit import import_circuit

A = ROOT / "artifacts/behavior"
E = ROOT / "examples/behavior"
BOARDS = {"en": ("native-revision", "board-test"), "kit": ("devkit-temperature", "hardware")}


def sources(tag):
    case, folder = BOARDS[tag]
    project = E / case / "ready/project"
    return (
        project / folder / "pcb-test-manifest.json",
        project / "design.json",
        A / "2026-12-13-pcb-electrical" / tag,
    )


def build(tag, output):
    case = E / BOARDS[tag][0]
    make = run_path(str(case / "workflow.py"))["make"]
    if tag == "en":
        make(A / "2026-12-13-native-revision", output)
    else:
        make(output)
    store = Store(output)
    before = store.load()
    need(before["revision"] == 12, "Expected the checked 12-step engineering record")
    state = import_circuit(store, *sources(tag), before["revision"])
    need(
        [r for r in state["stages"] if r["id"] != "electrical"] == before["stages"],
        "Circuit import unexpectedly changed another stage",
    )
    row = next(r for r in state["stages"] if r["id"] == "electrical")
    return {
        "board": tag,
        "revision": state["revision"],
        "electrical": row["status"],
        "review": len(row["blockers"]),
        "event": state["event"],
        "stages": {r["id"]: r["status"] for r in state["stages"]},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("--output", type=Path, required=True)
    opt = parser.parse_args()
    print(json.dumps(build(opt.board, opt.output), ensure_ascii=False, indent=2))
