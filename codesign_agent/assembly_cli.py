"""Host-facing local inspection of the original JLCEDA board and a pending proposal."""

import csv
from pathlib import Path
from zipfile import BadZipFile


def options(commands):
    group = commands.add_parser("assembly", help="嘉立创原生 PCB、BOM、贴片表、钢网及送审稿核对")
    tasks = group.add_subparsers(dest="assembly_action", required=True)
    job = tasks.add_parser("inspect")
    job.add_argument("manifest", type=Path)
    for name in ("design", "ipc", "bom", "cpl", "review", "output"):
        job.add_argument("--" + name, type=Path, required=True)
    tasks.add_parser("verify").add_argument("folder", type=Path)


def execute(args):
    from . import assembly, assembly_archive, workflow_assembly
    from .workflow import Store

    try:
        if args.command == "workflow":
            store = Store(args.spec)
            if args.workflow_action == "import-assembly":
                state = workflow_assembly.import_assembly(store, args.inspection, args.base_revision)
                return {
                    "status": "assembly_saved",
                    "revision": state["revision"],
                    "event": state["event"],
                    "stages": {s["id"]: s["status"] for s in state["stages"]},
                }
            return workflow_assembly.check_stored(store, args.revision)
        if args.assembly_action == "verify":
            return dict(verified=True, **assembly.receipt(assembly_archive.verify(args.folder)))
        report = assembly_archive.prepare(
            args.manifest,
            args.design,
            args.ipc,
            args.bom,
            args.cpl,
            args.review,
            args.review.parent / "production-report.json",
            args.output,
        )
        return assembly.receipt(report)
    except (
        AttributeError,
        ArithmeticError,
        ImportError,
        TypeError,
        IndexError,
        KeyError,
        StopIteration,
        BadZipFile,
        EOFError,
        csv.Error,
    ) as exc:
        raise ValueError(f"装配材料复核失败：{exc}") from exc
