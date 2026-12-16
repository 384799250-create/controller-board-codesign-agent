"""An assembly observation is a preflight of a proposal; it cannot grant approval."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from . import assembly, assembly_report
from . import assembly_archive as archive
from .production import dump, need, read_json, sha

VERSION = "0.6"
STAGE = ("assembly", "装配复核", ["pcb"])
NAMES = {
    "assembly.json": "装配记录与实际板图",
    "pads.csv": "逐焊盘比对表",
    "review.md": "装配复核单",
    archive.SNAPSHOT: "原生 PCB、BOM、贴片表、IPC、CAM 及两版审核资料",
}


def current(state):
    row = next((r for r in state["stages"] if r["id"] == "assembly"), None)
    need(row and row["status"] == "blocked" and row["evidence"], "No current assembly inspection")
    return row


def files(row, root):
    inventory = {Path(name).suffix: name for name in NAMES}
    need(
        len(row["evidence"]) == len(NAMES)
        and all(p["kind"] == "tool_execution" for p in row["evidence"])
        and {Path(p["path"]).suffix for p in row["evidence"]} == set(inventory),
        "Missing assembly inputs",
    )
    return {inventory[Path(p["path"]).suffix]: root / p["path"] for p in row["evidence"]}


def review_identity(state, root):
    from .workflow import _document_pairs

    stage = next(s for s in state["stages"] if s["id"] == "manufacturing")
    return [
        (p["sha256"], d) for p, d in _document_pairs(stage, root) if "release_eligible_from_records" in d
    ]


def matches(state, root, report):
    return review_identity(state, root) == [(report["inputs"]["production"], report["review"])]


def bind(state, root, report):
    from .workflow_circuit import bind as board_identity

    board_identity(state, root, report)
    need(
        report["project"] == state["project"]["id"] and matches(state, root, report),
        "Assembly proposal differs from the manufacturing record",
    )
    need(
        report["process_review"] == "required"
        and report["manufacturing_release"] is False
        and report["physical"] == "not_run"
        and report["review"]["status"] == "blocked",
        "Assembly review cannot grant release",
    )


def changed(state, root):
    row = next((r for r in state["stages"] if r["id"] == "assembly"), None)
    return bool(
        row
        and row["status"] == "blocked"
        and not matches(state, root, read_json(files(row, root)["assembly.json"]))
    )


def validate(state, root, checked):
    try:
        _validate(state, root, checked)
    except (
        AttributeError,
        ArithmeticError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        RecursionError,
    ) as exc:
        raise ValueError(f"Malformed assembly evidence: {exc}") from exc


def _validate(state, root, checked):
    event = state["event"]
    importing = event["kind"] == "assembly_import"
    if state["workflow_version"] != VERSION:
        need(not importing, "Assembly inspection requires workflow 0.6")
        return
    revision = state["revision"]
    need(type(revision) is int and revision > 1, "Invalid assembly revision")
    prev = read_json(root / "revisions" / f"{revision - 1:06d}.json")
    old = next((r for r in prev["stages"] if r["id"] == "assembly"), None)
    row = next(r for r in state["stages"] if r["id"] == "assembly")
    reserved = {p["sha256"] for entry in (row, old) if entry for p in entry["evidence"]}
    for stage in state["stages"]:
        if stage["id"] in ("physical", "manufacturing", "user_test") and stage["status"] != "stale":
            need(
                not any(
                    p["sha256"] in reserved
                    and p["kind"] in ("physical_measurement", "factory_reply", "user_feedback")
                    for p in stage["evidence"]
                ),
                "Assembly output cannot certify an external action",
            )
    if not importing:
        need(
            old is not None
            and (
                row["status"] in ("pending", "not_applicable")
                and not row["evidence"]
                or row["evidence"] == old["evidence"]
            ),
            "Use import-assembly to change evidence",
        )
        if (
            row["status"] in ("stale", "not_applicable")
            or row["status"] == "pending"
            and not row["evidence"]
        ):
            return
        need(old["status"] == "blocked", "Expired assembly inspection cannot be revived")
    paths = files(current(state), root)
    key = ("assembly", tuple((p["path"], p["sha256"]) for p in row["evidence"]))
    if key not in checked:
        report = read_json(paths["assembly.json"])
        archive.read_bound(paths[archive.SNAPSHOT], report)
        for name, raw in assembly_report.files(report).items():
            need(paths[name].read_bytes() == raw, "Assembly evidence differs: " + name)
        checked[key] = report
    report = checked[key]
    bind(state, root, report)
    need(row["blockers"] == assembly_report.concerns(report), "Missing assembly findings")
    if importing:
        need(
            event["stage"] == "assembly"
            and event["assembly_sha256"] == report["assembly_sha256"]
            and event["candidate_sha256"] == report["review"]["candidate_sha256"]
            and event["sources_sha256"] == sha(paths[archive.SNAPSHOT]),
            "Assembly event identity differs",
        )


def import_assembly(store, folder, revision):
    from .workflow import affected_stages, now

    old = store.load()
    need(old["revision"] == revision, "Revision conflict: reload before recording")
    need(
        next(s for s in old["stages"] if s["id"] == "manufacturing")["status"]
        in ("blocked", "in_progress"),
        "A current pending proposal is required",
    )
    folder = Path(folder).resolve()
    snapshot = sha(folder / archive.SNAPSHOT)
    report = archive.verify(folder)
    bind(old, store.root, report)
    need(snapshot == sha(folder / archive.SNAPSHOT), "Assembly input changed during replay")
    state = deepcopy(old)
    stages = {r["id"]: r for r in state["stages"]}
    if "assembly" in stages and stages["assembly"]["status"] == "blocked":
        previous = read_json(files(stages["assembly"], store.root)["assembly.json"])
        need(previous["assembly_sha256"] != report["assembly_sha256"], "Assembly review already current")
    for key in ("electrical", "bench"):
        if key not in stages:
            state["stages"].append(
                {
                    "id": key,
                    "status": "pending",
                    "note": "尚未导入本版资料。",
                    "blockers": [],
                    "evidence": [],
                    "stale_reason": "",
                }
            )
    if "assembly" not in stages:
        stages["assembly"] = {"id": "assembly"}
        state["stages"].append(stages["assembly"])
    state["workflow_version"] = VERSION
    stats = report["stats"]
    note = f"已核对 {stats['parts']} 个位号、{stats['pads']} 个实体焊盘、{stats['top_paste']} 个钢网开口。工艺待确认，未放行。"
    outputs = assembly_report.files(report)
    proofs = [
        {
            "path": name,
            "kind": "tool_execution",
            "description": desc,
            "sha256": snapshot if name == archive.SNAPSHOT else sha256(outputs[name]).hexdigest(),
        }
        for name, desc in NAMES.items()
    ]
    with store.lock:
        need(store.load() == old, "Revision conflict: reload before recording")
        stages["assembly"].update(
            status="blocked",
            note=note,
            blockers=assembly_report.concerns(report),
            evidence=store._copy_evidence(proofs, folder),
            stale_reason="",
        )
        affected = []
        for key in sorted(affected_stages(state, {"assembly"}) - {"assembly", "manufacturing"}):
            if stages[key]["status"] in ("completed", "awaiting_user", "in_progress"):
                stages[key].update(status="stale", stale_reason="装配核对已更新，需要重新确认。")
                affected.append(key)
        state.update(
            revision=revision + 1,
            created_at=now(),
            event={
                "kind": "assembly_import",
                "stage": "assembly",
                "note": note,
                "affected": affected,
                "sources_sha256": snapshot,
                "assembly_sha256": report["assembly_sha256"],
                "candidate_sha256": report["review"]["candidate_sha256"],
            },
        )
        return store._save(state)


def check_stored(store, revision=None):
    state = store.load(revision)
    paths = files(current(state), store.root)
    report = archive.replay(paths[archive.SNAPSHOT])
    need(dump(report) == dump(read_json(paths["assembly.json"])), "Stored assembly replay differs")
    bind(state, store.root, report)
    return dict(revision=state["revision"], verified=True, **assembly.receipt(report))


def data(store, revision):
    state = store.load(revision)
    report = read_json(files(current(state), store.root)["assembly.json"])
    return {
        "revision": revision,
        "report": report,
        "historical": read_json(store.root / "HEAD.json")["revision"] != revision,
    }


def view(store, revision):
    result = data(store, revision)
    return assembly_report.page(revision, result["report"]["assembly_sha256"])


def download(store, revision, name):
    need(name in NAMES, "Unknown assembly export")
    path = files(current(store.load(revision)), store.root)[name]
    mime = "text/plain; charset=utf-8" if name.endswith((".json", ".md")) else "application/octet-stream"
    return path.read_bytes(), mime
