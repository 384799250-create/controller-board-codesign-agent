"""Host-facing capture commands. End users can provide the raw export and wiring notes."""

from pathlib import Path
from zipfile import BadZipFile

from . import bench_archive, scope
from . import scope_archive as archive
from .production import need


def options(commands):
    group = commands.add_parser("scope", help="按嘉立创测点计划筛查同步电压 CSV；不签发实板结论")
    tasks = group.add_subparsers(dest="scope_action", required=True)
    for action in ("capture", "replay", "verify"):
        task = tasks.add_parser(action)
        task.add_argument("--plan", type=Path, required=True)
        if action == "verify":
            task.add_argument("folder", type=Path)
            continue
        task.add_argument("--output", type=Path, required=True)
        if action == "replay":
            task.add_argument("--study", type=Path, required=True)
            task.add_argument("--case", required=True, help="已有工况名或 all")
            continue
        task.add_argument("csv", type=Path)
        task.add_argument("--source", choices=["fixture", "scope"], required=True)
        task.add_argument("--step", choices=list(scope.MODES), required=True)
        task.add_argument("--mode", choices=list(scope.TITLE), required=True)
        task.add_argument("--conditions", required=True)
        task.add_argument("--ground", required=True)
        task.add_argument(
            "--channel", required=True, action="append", help="列名=网络@焊盘，例如 CH1=VDD33@J1.1"
        )
        task.add_argument("--stable-s", type=float, help="供电稳定时刻，单位秒；与 CSV 同一时间轴")
        task.add_argument("--stable-basis", help="判断供电稳定的依据")
        task.add_argument("--wiring", type=Path, help="仪器接线记录，UTF-8 文本")
        for field in scope.INSTRUMENT:
            task.add_argument("--" + field.replace("_", "-"))


def settings(args):
    channels = {}
    for statement in args.channel:
        name, eq, rest = statement.partition("=")
        net, at, pin = rest.partition("@")
        need(
            name and eq and net and at and pin and name not in channels, "Use one NAME=NET@PIN per channel"
        )
        channels[name] = {"net": net, "pin": pin}
    origin = {field: getattr(args, field) for field in scope.INSTRUMENT if getattr(args, field) is not None}
    return {
        "source": args.source,
        "mode": args.mode,
        "step": args.step,
        "channels": channels,
        "ground": args.ground,
        "conditions": args.conditions,
        "stable_s": args.stable_s,
        "stable_basis": args.stable_basis,
        "origin": origin,
    }


def execute(args):
    from .transients import studies

    try:
        if args.command == "workflow":
            from .workflow import Store
            from .workflow_scope import check_stored, import_captures

            store = Store(args.spec)
            if args.workflow_action == "import-scope":
                state = import_captures(store, args.capture, args.base_revision)
                return {
                    "status": "scope_saved",
                    "revision": state["revision"],
                    "event": state["event"],
                    "stages": {s["id"]: s["status"] for s in state["stages"]},
                }
            return check_stored(store, args.revision)
        if args.scope_action == "capture":
            report = archive.capture(args.plan, settings(args), args.csv, args.wiring, args.output)
        else:
            plan = bench_archive.verify(args.plan)
            if args.scope_action == "verify":
                report = archive.verify(plan, args.folder)
            elif args.case == "all":
                need(not args.output.exists(), "Use a new folder for each set")
                rows = [
                    archive.replay(plan, args.study, c.key, args.output / c.key)
                    for c in studies(plan["basis"])
                ]
                return {
                    "status": "references_only",
                    "cases": len(rows),
                    "samples": sum(r["sampling"]["samples"] for r in rows),
                    "review": [
                        r["acquisition"]["origin"]["case"]
                        for r in rows
                        if r["screening"] != "within_window"
                    ],
                    "physical_acceptance": "pending",
                    "approvals": "none",
                }
            else:
                report = archive.replay(plan, args.study, args.case, args.output)
        return archive.receipt(report)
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
    ) as error:
        raise ValueError(f"波形资料复核失败：{error}") from error
