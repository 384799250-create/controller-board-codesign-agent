"""Append-only waveform receipts; separate from physical sign-off and bench preparation."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from . import scope_archive as archive
from . import workflow_bench, workflow_circuit
from .production import SHA, dump, need, read_json, sha

VERSION = "0.5"


def active(state, root):
    rows = {r["id"]: r for r in state["stages"]}
    plan = study = None
    if rows["bench"]["status"] == "completed":
        plan = read_json(workflow_bench.sources(rows["bench"], root)["plan.json"])
    if rows["electrical"]["status"] in ("completed", "blocked"):
        study = read_json(workflow_circuit.identify(rows["electrical"], root)[".json"])
    return plan, study


def applicable(row, plan, study):
    if not plan or row["plan_sha256"] != plan["plan_sha256"]:
        return False
    if row["source"] != "simulation":
        return True
    return bool(study and study["study_sha256"] == row["study_sha256"] and study["basis"] == plan["basis"])


def summary(report, digest, revision):
    meta = report["acquisition"]
    return {
        "revision": revision,
        "sha256": digest,
        "plan_sha256": report["board"]["plan_sha256"],
        "capture_sha256": report["capture_sha256"],
        "samples_sha256": report["samples_sha256"],
        "input_hashes": sorted(report["files_sha256"].values()),
        "study_sha256": meta["origin"].get("study_sha256"),
        "step": meta["step"],
        "mode": meta["mode"],
        "source": meta["source"],
        "title": meta["conditions"],
        "serial": meta["origin"].get("serial"),
        "case": meta["origin"].get("case"),
        "screening": report["screening"],
        "samples": report["sampling"]["samples"],
        "issues": report["issues"],
        "flags": report["flags"],
    }


def checked_path(root, item):
    digest = item["sha256"]
    need(isinstance(digest, str) and SHA.fullmatch(digest), "Missing capture digest")
    path = (root / "evidence" / (digest + ".zip")).resolve()
    need(
        path.is_relative_to((root / "evidence").resolve()) and path.is_file() and sha(path) == digest,
        "Changed or missing scope bundle",
    )
    return path


def rows_for(state, root):
    if not state.get("captures"):
        return []
    plan, study = active(state, root)
    return [r for r in state["captures"] if current_item(state, r) and applicable(r, plan, study)]


def counts(rows):
    return {
        "total": len(rows),
        "instrument": sum(r["source"] == "scope" for r in rows),
        "reference": sum(r["source"] != "scope" for r in rows),
        "review": sum(r["screening"] == "review" for r in rows),
        "insufficient": sum(r["screening"] == "insufficient" for r in rows),
        "samples": sum(r["samples"] for r in rows),
    }


def verify_row(root, plan, item, checked):
    key = ("scope", item["sha256"], item["plan_sha256"])
    if key not in checked:
        path = checked_path(root, item)
        report, _ = archive.verify_bundle(plan, path)
        checked[key] = report
    need(
        dump(item) == dump(summary(checked[key], item["sha256"], item["revision"])),
        "Capture index differs from its underlying report",
    )
    return checked[key]


def expire(state):
    """Call before saving a revision. Re-importing identical inputs does not revive old readings."""
    if state.get("workflow_version") not in (VERSION,"0.6") or "captures" not in state:
        return
    rows = {r["id"]: r["status"] for r in state["stages"]}
    revision = state["revision"]
    event = state["event"]["kind"]
    if rows["bench"] != "completed" or event == "bench_import":
        state["scope_from"]["plan"] = revision
    if rows["electrical"] not in ("completed", "blocked") or event in ("circuit_import", "circuit_run"):
        state["scope_from"]["study"] = revision


def current_item(state, item):
    limit = state["scope_from"]
    return item["revision"] >= limit["plan"] and (
        item["source"] != "simulation" or item["revision"] >= limit["study"]
    )


def check_duplicate(root, state, item, prior, history):
    """Only deterministic references can recur, once per new solver execution."""
    if prior is None:
        return
    message = "Existing samples cannot be re-labelled as a new capture"
    need(
        item["source"] == prior["source"] == "simulation"
        and item["case"] == prior["case"]
        and item["revision"] > prior["revision"],
        message,
    )

    def snapshot(version):
        if version == state["revision"]:
            return state
        if version not in history:
            history[version] = read_json(root / "revisions" / f"{version:06d}.json")
        return history[version]

    boundary = snapshot(item["revision"])["scope_from"]["study"]
    need(prior["revision"] < boundary < item["revision"], message)
    run = snapshot(boundary)
    need(
        run["revision"] == boundary
        and run["event"]["kind"] == "circuit_run"
        and run["event"]["study_sha256"] == item["study_sha256"],
        message,
    )
    if ("run", boundary) not in history:
        study = read_json(workflow_circuit.identify(workflow_circuit.current(run), root)[".json"])
        workflow_circuit.check_event(run, root, study)
        history[("run", boundary)] = True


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
    ) as error:
        raise ValueError(f"Malformed scope evidence: {error}") from error


def _validate(state, root, checked):
    if state["workflow_version"]=="0.6" and "captures" not in state:
        prev=read_json(root/"revisions"/f"{state['revision']-1:06d}.json")
        need("captures" not in prev and "scope_from" not in state and state["event"]["kind"]!="scope_import",
             "Assembly cannot discard capture history")
        return
    if state["workflow_version"] not in (VERSION,"0.6"):
        need(
            "captures" not in state
            and "scope_from" not in state
            and state["event"]["kind"] != "scope_import",
            "Captures require workflow 0.5",
        )
        return
    revision = state["revision"]
    need(type(revision) is int and revision > 1, "Invalid capture revision")
    prev = read_json(root / "revisions" / f"{revision - 1:06d}.json")
    earlier = prev.get("captures", [])
    records = state["captures"]
    need(
        isinstance(records, list) and 1 <= len(records) <= 512 and records[: len(earlier)] == earlier,
        "Changed capture history",
    )
    expected = {**state, "scope_from": prev.get("scope_from", {"plan": revision, "study": revision}).copy()}
    expire(expected)
    need(expected["scope_from"] == state["scope_from"], "Invalid capture applicability")
    new = records[len(earlier) :]
    event = state["event"]
    need(bool(new) == (event["kind"] == "scope_import"), "Capture history must be extended by import-scope")
    if new:
        need(
            event["stage"] == "bench"
            and event["captures"] == [x["capture_sha256"] for x in new]
            and event["counts"] == counts(new)
            and all(x["revision"] == revision for x in new),
            "Inconsistent scope import",
        )
    plan, study = active(state, root)
    seen, history = {}, {}
    reserved = set()
    for item in records:
        samples = item["samples_sha256"]
        check_duplicate(root, state, item, seen.get(samples), history)
        seen[samples] = item
        reserved.update([item["sha256"], *item["input_hashes"]])
        if not current_item(state, item):
            continue
        need(applicable(item, plan, study), "Wrong source study or expired capture plan")
        report = verify_row(root, plan, item, checked)
        reserved.add(sha256(archive.encoded(report)).hexdigest())
    # No capture, raw CSV or wiring text may be submitted in lieu of a
    # separate physical test and sign-off record.
    for row in state["stages"]:
        if row["id"] == "physical" and row["status"] != "stale":
            need(
                not any(
                    p["sha256"] in reserved for p in row["evidence"] if p["kind"] == "physical_measurement"
                ),
                "Scope material alone is not a physical measurement record",
            )


def import_captures(store, folders, revision):
    from .workflow import now

    old = store.load()
    need(old["revision"] == revision, "Revision conflict: reload before recording")
    workflow_bench.current(old)
    plan, study = active(old, store.root)
    state = deepcopy(old)
    records = state.setdefault("captures", [])
    need(1 <= len(folders) <= 32 and len(records) + len(folders) <= 512, "Unexpected capture count")
    entries = []
    proofs = []
    seen = {i["samples_sha256"]: i for i in records}
    history = {}
    pending = dict(state, revision=revision + 1)
    for path in folders:
        folder = Path(path).resolve()
        bundle = folder / archive.NAME
        digest = sha(bundle)
        report = archive.verify(plan, folder)
        item = summary(report, digest, revision + 1)
        need(applicable(item, plan, study), "Wrong source study or expired capture plan")
        samples = item["samples_sha256"]
        check_duplicate(store.root, pending, item, seen.get(samples), history)
        seen[samples] = item
        entries.append(item)
        proofs.append(
            {
                "kind": "tool_execution",
                "description": "波形记录与复算材料",
                "sha256": digest,
                "path": str(bundle),
            }
        )
    with store.lock:
        need(store.load() == old, "Revision conflict: reload before recording")
        store._copy_evidence(proofs, store.root)
        records.extend(entries)
        tally = counts(entries)
        state.setdefault("scope_from", {"plan": revision + 1, "study": revision + 1})
        changes = []
        if tally["instrument"]:
            for row in state["stages"]:
                if row["id"] in ("physical", "delivery") and row["status"] == "completed":
                    changes.append(row["id"])
                    row.update(status="stale", stale_reason="新增仪器记录，需重新审核实板结论。")
        note = (
            f"新增 {tally['reference']} 份参考、{tally['instrument']} 份仪器声明。波形筛查不签发实板结论。"
        )
        state.update(
            workflow_version="0.6" if old["workflow_version"]=="0.6" else VERSION,
            revision=revision + 1,
            created_at=now(),
            event={
                "kind": "scope_import",
                "stage": "bench",
                "note": note,
                "affected": changes,
                "captures": [r["capture_sha256"] for r in entries],
                "counts": tally,
            },
        )
        return store._save(state)


def check_stored(store, revision=None):
    state = store.load(revision)
    workflow_bench.current(state)
    items = rows_for(state, store.root)
    need(items, "No current capture for this revision")
    return {
        "status": "scope_records_verified",
        "revision": state["revision"],
        "counts": counts(items),
        "superseded": len(state["captures"]) - len(items),
        "cases": [
            {
                "step": r["step"],
                "case": r["case"],
                "source": r["source"],
                "screening": r["screening"],
                "capture_sha256": r["capture_sha256"],
            }
            for r in items
        ],
        "physical_acceptance": "pending",
        "approvals": "none",
    }
