"""Serve only validated captures for the requested revision."""

from pathlib import Path

from . import scope, scope_archive
from . import workflow_scope as ws
from .production import need, read_json
from .scope_csv import parse

WEB = Path(__file__).parent / "web"


def listing(store, revision):
    state = store.load(revision)
    items = ws.rows_for(state, store.root)
    need(items, "No current capture for this revision")
    plan, _ = ws.active(state, store.root)
    return {
        "revision": revision,
        "board": scope.identity(plan),
        "history": revision != read_json(store.root / "HEAD.json")["revision"],
        "title": state["project"]["title"],
        "items": items,
        "totals": ws.counts(items),
        "steps": [{"id": s["id"], "title": s["title"], "expect": s["expect"]} for s in plan["steps"]],
    }


def select(store, revision, key):
    state = store.load(revision)
    item = next((x for x in ws.rows_for(state, store.root) if x["capture_sha256"] == key), None)
    need(item, "Unknown or stale waveform")
    path = ws.checked_path(store.root, item)
    plan, _ = ws.active(state, store.root)
    report, files = scope_archive.verify_bundle(plan, path)
    return report, files, path


def data(store, revision, key):
    report, files, _ = select(store, revision, key)
    trace = parse(files["trace.csv"])
    nets = {net: trace.channels[row["channel"]] for net, row in report["sites"]["signals"].items()}
    return {"revision": revision, "report": report, "times": trace.time, "signals": nets}


def page(store, revision):
    listing(store, revision)
    return (WEB / "scope.html").read_bytes()


def download(store, revision, key, name):
    need(name in ("trace.csv", "scope.json", "capture.zip"), "Unknown capture file")
    report, files, path = select(store, revision, key)
    if name == "scope.json":
        return scope_archive.encoded(report), "text/plain; charset=utf-8"
    return (files[name] if name == "trace.csv" else path.read_bytes()), "application/octet-stream"
