"""Versioned test plans are preparation, never evidence of a measurement."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from . import bench_archive as archive
from . import bench_report
from .production import dump, need, read_json, sha

STAGE = ("bench", "测点与验收计划", ["pcb", "firmware"])
NAMES = {
    "plan.json": "板面测点、网络与版本",
    "points.csv": "全部位置及原始坐标",
    "checklist.md": "实板验收单 · 待测",
    archive.SNAPSHOT: "复核输入 · 原生 PCB、CAM、IPC 及适用固件",
}


def current(state):
    row = next((r for r in state["stages"] if r["id"] == "bench"), None)
    need(row and row["status"] == "completed", "No current bench plan")
    return row


def sources(row, root):
    inventory = {Path(name).suffix: name for name in NAMES}
    need(
        len(row["evidence"]) == len(NAMES)
        and all(p["kind"] == "tool_execution" for p in row["evidence"])
        and {Path(p["path"]).suffix for p in row["evidence"]} == set(inventory),
        "Missing bench plan evidence",
    )
    return {inventory[Path(p["path"]).suffix]: root / p["path"] for p in row["evidence"]}


def active_board(state, root):
    from .workflow import _stage_documents

    pcb = next(s for s in state["stages"] if s["id"] == "pcb")
    docs = [d for d in _stage_documents(pcb, root) if "pcb_test_version" in d]
    need(len(docs) == 1 and pcb["status"] == "completed", "One active PCB report required")
    return docs[0]


def review_ipc(state, root, report):
    """Only compare the single-board export if an active review lists it."""
    from .workflow import _stage_documents

    stage = next(s for s in state["stages"] if s["id"] == "manufacturing")
    if stage["status"] not in ("completed", "blocked", "in_progress"):
        return "no_current_review"
    reviews = [
        doc
        for doc in _stage_documents(stage, root)
        if doc.get("purpose") == "actual" and "release_eligible_from_records" in doc
    ]
    need(len(reviews) <= 1, "Ambiguous manufacturing review for bench plan")
    if not reviews:
        return "no_current_review"
    review = reviews[0]
    entries = [f for f in review["files"] if f["id"] == "ipc" or f["name"].casefold().endswith(".ipc")]
    if not entries and "i2c" not in report["basis"]:
        return "not_listed"
    need(
        len(entries) == 1
        and entries[0]["id"] == "ipc"
        and entries[0]["role"] == "additional"
        and entries[0]["name"] == "ipc356.ipc",
        "Expected one single-board IPC in manufacturing review",
    )
    return "matched" if entries[0]["sha256"] == report["contact_audit"]["ipc_sha256"] else "different"


def review_changed(state, root):
    """A replacement manufacturing record can supersede an otherwise unchanged plan."""
    plan = next((s for s in state["stages"] if s["id"] == "bench"), None)
    if not plan or plan["status"] != "completed":
        return False
    report = read_json(sources(plan, root)["plan.json"])
    return review_ipc(state, root, report) == "different"


def check_measurement(state, root, plan):
    """An exported instruction sheet or existing upstream file is not an observation."""
    physical = next(r for r in state["stages"] if r["id"] == "physical")
    if physical["status"] in ("stale", "not_applicable"):
        return
    other = {
        p["sha256"]
        for s in state["stages"]
        if s["id"] not in ("physical", "delivery")
        for p in s["evidence"]
    }
    for p in physical["evidence"]:
        if p["kind"] != "physical_measurement":
            continue
        need(p["sha256"] not in other, "Existing workflow evidence is not a physical measurement")
        need(Path(p["path"]).suffix.lower() not in (".csv",".zip",".gz",".dat"),
             "A raw trace or archive is not a physical measurement record; submit a separate report")
        if p["path"].endswith(".json"):
            from .bench import SCHEMA
            from .scope import SCHEMA as SCOPE

            doc = read_json(root / p["path"])
            need(
                not isinstance(doc, dict) or doc.get("schema") not in (SCHEMA, SCOPE, "pcb-circuit-v1", "jlc-assembly-v1"),
                "A bench plan or scope report is not a physical measurement",
            )
        need(plan["status"] == "completed", "Physical observations require a current bench plan")


def bind(state, root, report):
    from .workflow_circuit import bind as board_identity

    board_identity(state, root, report)
    need(report["project"] == state["project"]["id"], "Incorrect bench project")
    opts = state["firmware"]
    row = next(s for s in state["stages"] if s["id"] == ("firmware" if opts["generate"] else "solution"))
    images = [p["sha256"] for p in row["evidence"] if p["kind"] == "firmware_image"]
    fw = report["firmware"]
    need(
        row["status"] == "completed"
        and (
            images == [fw["merged_sha256"]]
            if fw
            else not images and not opts["runnable"] and not opts["generate"]
        ),
        "Bench firmware differs from the active workflow",
    )
    if fw:
        links = {p["sha256"] for p in row["evidence"] if p["path"].endswith(".elf")}
        need(not links or links == {fw["elf_sha256"]}, "Bench ELF differs from current workflow")
    need(
        review_ipc(state, root, report) != "different",
        "Bench IPC differs from the current manufacturing review",
    )


def validate_stage(state, root, row, checked):
    try:
        _validate_stage(state, root, row, checked)
    except (
        AttributeError,
        ArithmeticError,
        IndexError,
        KeyError,
        TypeError,
        RecursionError,
        StopIteration,
    ) as exc:
        raise ValueError(f"Malformed bench evidence: {exc}") from exc


def _validate_stage(state, root, row, checked):
    if row["status"] != "not_applicable":
        check_measurement(state, root, row)
    event = state["event"]
    if event["kind"] == "bench_import":
        need(row["status"] == "completed" and event["stage"] == "bench", "Missing imported plan")
    if row["status"] in ("not_applicable", "stale"):
        return
    if row["status"] == "pending" and not row["evidence"]:
        return
    need(row["status"] == "completed", "Use workflow import-bench to prepare the plan")
    files = sources(row, root)
    pcb = active_board(state, root)
    key = ("bench", tuple((p["path"], p["sha256"]) for p in row["evidence"]), sha256(dump(pcb)).hexdigest())
    if key not in checked:
        report = archive.replay(files[archive.SNAPSHOT], recorded=pcb)
        need(
            dump(read_json(files["plan.json"])) == dump(report)
            and files["points.csv"].read_bytes() == bench_report.points_csv(report)
            and files["checklist.md"].read_bytes() == bench_report.checklist(report).encode(),
            "Bench plan or exported positions differ from the native board",
        )
        checked[key] = report
    report = checked[key]
    bind(state, root, report)
    if event["kind"] == "bench_import":
        need(event["plan_sha256"] == report["plan_sha256"], "Incorrect bench event identity")


def import_plan(store, folder, revision):
    from .workflow import affected_stages, now

    old = store.load()
    need(old["revision"] == revision, "Revision conflict: reload before recording")
    folder = Path(folder).resolve()
    report = archive.verify(folder)
    bind(old, store.root, report)
    rows = {r["id"]: r for r in old["stages"]}
    if "bench" in rows and rows["bench"]["status"] == "completed":
        prior = read_json(sources(rows["bench"], store.root)["plan.json"])
        need(prior["plan_sha256"] != report["plan_sha256"], "Bench plan already current")
    with store.lock:
        need(store.load() == old, "Revision conflict: reload before recording")
        state = deepcopy(old)
        if "electrical" not in rows:
            state["stages"].append(
                {
                    "id": "electrical",
                    "status": "pending",
                    "note": "尚未导入本版局部电路分析。",
                    "blockers": [],
                    "evidence": [],
                    "stale_reason": "",
                }
            )
        if "bench" not in rows:
            state["stages"].append({"id": "bench"})
        if state["workflow_version"] not in ("0.5","0.6"):
            state["workflow_version"] = "0.4"
        bench = next(s for s in state["stages"] if s["id"] == "bench")
        proofs = [
            {"path": name, "sha256": sha(folder / name), "kind": "tool_execution", "description": desc}
            for name, desc in NAMES.items()
        ]
        a = report["contact_audit"]
        note = f"已核对 {a['ipc_pads']} 个焊盘、{a['ipc_vias']} 个过孔，准备 {len(report['steps'])} 项实板检查。未执行飞针或实板测量。"
        bench.update(
            status="completed",
            note=note,
            blockers=[],
            evidence=store._copy_evidence(proofs, folder),
            stale_reason="",
        )
        affected = affected_stages(state, {"bench"}) - {"bench"}
        if "electrical" not in rows:
            affected |= affected_stages(state, {"electrical"}) - {"electrical"}
        changed = []
        for row in state["stages"]:
            if row["id"] in affected and row["status"] in ("completed", "awaiting_user", "in_progress"):
                changed.append(row["id"])
                row.update(status="stale", stale_reason="测点计划更新，需按本版重新核实。")
        state.update(
            revision=revision + 1,
            created_at=now(),
            event={
                "kind": "bench_import",
                "stage": "bench",
                "note": note,
                "affected": changed,
                "plan_sha256": report["plan_sha256"],
            },
        )
        return store._save(state)


def check_stored(store, revision=None):
    state = store.load(revision)
    files = sources(current(state), store.root)
    report = archive.replay(files[archive.SNAPSHOT])
    need(dump(report) == dump(read_json(files["plan.json"])), "Stored bench replay differs")
    bind(state, store.root, report)
    return dict(
        revision=state["revision"],
        review_ipc=review_ipc(state, store.root, report),
        **archive.receipt(report, verified=True),
    )


def view(store, revision):
    row = current(store.load(revision))
    report = read_json(sources(row, store.root)["plan.json"])
    return bench_report.page(revision=revision, digest=report["plan_sha256"])


def data(store, revision):
    from .workflow_circuit import identify

    state = store.load(revision)
    row = current(state)
    report = read_json(sources(row, store.root)["plan.json"])
    study = next(
        (r for r in state["stages"] if r["id"] == "electrical" and r["status"] in ("completed", "blocked")),
        None,
    )
    cases = {}
    if study:
        result = read_json(identify(study, store.root)[".json"])
        if result["basis"] == report["basis"]:
            cases = {q["id"]: q["title"] for q in result["cases"]}
    return {
        "revision": revision,
        "report": report,
        "cases": cases,
        "review_ipc": review_ipc(state, store.root, report),
        "historical": revision != read_json(store.root / "HEAD.json")["revision"],
    }


def download(store, revision, name):
    need(name in NAMES, "Unknown bench file")
    path = sources(current(store.load(revision)), store.root)[name]
    mime = "text/plain; charset=utf-8" if name.endswith((".md", ".json")) else "application/octet-stream"
    return path.read_bytes(), mime
