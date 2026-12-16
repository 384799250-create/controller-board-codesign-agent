"""Presentation-only layouts and a read-only projection of the active JLCEDA evidence."""

import hashlib
import os
import re
from contextlib import contextmanager
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from .production import fields, need, read_json, write_json
from .workflow import _document_pairs


def board(snapshot, root):
    rows = {r["id"]: r for r in snapshot["stages"]}
    if rows["pcb"]["status"] != "completed":
        return None
    docs = [
        d
        for _, d in _document_pairs(rows["pcb"], root)
        if d.get("status") == "pcb_connectivity_checks_passed"
        and d.get("pcb_test_version") == "0.1"
    ]
    if len(docs) != 1:
        return None
    pcb = docs[0]
    native = pcb.get("native_consistency") or {}
    if not (
        pcb.get("pcb_uuid")
        and pcb.get("source_files_sha256")
        and native.get("physical_pads")
    ):
        return None
    if not isinstance(native.get("networks"), dict) or not native.get("outline_mm"):
        return None
    result = {
        "uuid": pcb["pcb_uuid"],
        "parts": {},
        "nets": native["networks"],
        "pads": native["physical_pads"],
        "outline": native["outline_mm"],
    }
    for key in ("assembly", "bench", "electrical"):
        if not rows.get(key, {}).get(
            {"assembly": "assembly", "electrical": "study", "bench": "plan"}[key]
        ):
            continue
        for _, data in _document_pairs(rows[key], root):
            b = data.get("basis")
            if not isinstance(b, dict) or not isinstance(b.get("parts"), dict):
                continue
            if (
                b.get("pcb_uuid") == pcb["pcb_uuid"]
                and b.get("source_files_sha256") == pcb["source_files_sha256"]
                and b.get("nets") == result["nets"]
            ):
                result.update(
                    parts=b["parts"], harness=b.get("harness"), i2c=b.get("i2c")
                )
                return result
    return result


def view(store, revision):
    snap = store.view(revision)
    snap["draft_key"] = hashlib.sha256(str(store.root).encode()).hexdigest()[:20]
    snap["board"] = board(snap, store.root)
    snap["layouts"] = {
        key: load_layout(store, key, snap["state"]["revision"])
        for key in ("flow", "hardware")
    }
    return snap


def path_for(store, mode, revision):
    need(
        mode in ("flow", "hardware") and type(revision) is int and revision > 0,
        "Invalid canvas",
    )
    return store.root / f"canvas-{revision:06d}-{mode}.json"


def load_layout(store, mode, revision):
    path = path_for(store, mode, revision)
    if not path.is_file():
        return {"serial": 0, "layout": None}
    data = read_json(path)
    fields(data, ["serial", "layout"], "saved canvas")
    need(type(data["serial"]) is int and data["serial"] > 0, "Invalid saved serial")
    validate_layout(data["layout"])
    return data


def validate_layout(layout):
    fields(layout, ["positions", "viewport", "groups", "notes", "links"], "canvas")
    pos = layout["positions"]
    need(isinstance(pos, dict) and len(pos) <= 300, "Too many nodes")

    def coord(v):
        return type(v) in (float, int) and abs(v) <= 10_000_000 and isfinite(v)

    def name(v):
        return isinstance(v, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,90}", v)

    for k, p in pos.items():
        fields(p, ["x", "y"], "point")
        need(name(k) and all(coord(v) for v in p.values()), "Invalid node position")
    v = layout["viewport"]
    if v is not None:
        fields(v, ["x", "y", "zoom"], "viewport")
        need(
            all(coord(a) for a in v.values()) and 0.08 <= v["zoom"] <= 2.6,
            "Invalid viewport",
        )
    seen = set()
    pairs = set()
    used = set()
    for kind, keys in (
        ("notes", ["id", "title"]),
        ("groups", ["id", "title", "members", "collapsed"]),
        ("links", ["id", "source", "target", "draft"]),
    ):
        need(
            isinstance(layout[kind], list) and len(layout[kind]) <= 100,
            "Too many canvas items",
        )
        for item in layout[kind]:
            fields(item, keys, kind)
            key = item["id"]
            need(
                name(key) and key.startswith(kind[0] + "-") and key not in seen,
                "Invalid canvas item",
            )
            seen.add(key)
            if kind == "links":
                need(
                    item["draft"] is True
                    and name(item["source"])
                    and name(item["target"])
                    and item["source"] in pos
                    and item["target"] in pos
                    and item["source"] != item["target"],
                    "Invalid proposal link",
                )
                pair = (item["source"], item["target"])
                need(pair not in pairs, "Duplicate proposal")
                pairs.add(pair)
                continue
            need(
                isinstance(item["title"], str)
                and item["title"].strip()
                and len(item["title"]) <= (500 if kind == "notes" else 40),
                "Invalid note or group title",
            )
            if kind == "notes":
                need(key in pos, "Missing note position")
            else:
                ids = item["members"]
                need(
                    type(item["collapsed"]) is bool
                    and isinstance(ids, list)
                    and 2 <= len(ids) <= len(pos)
                    and all(name(i) for i in ids)
                    and len(ids) == len(set(ids))
                    and set(ids) <= pos.keys()
                    and not used.intersection(ids),
                    "Overlapping or missing group members",
                )
                used.update(ids)


@contextmanager
def _writer(root):
    """Serialize layout compare-and-replace across loopback servers."""
    with (root / ".canvas.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Revision conflict: canvas busy") from exc
        yield


def save_layout(store, body):
    fields(body, ["revision", "mode", "serial", "layout"], "layout update")
    mode, rev = body["mode"], body["revision"]
    dest = path_for(store, mode, rev)
    validate_layout(body["layout"])
    with store.lock, _writer(store.root):
        need(
            read_json(store.root / "HEAD.json")["revision"] == rev,
            "Revision conflict: reload canvas",
        )
        old = load_layout(store, mode, rev)
        need(
            type(body["serial"]) is int and body["serial"] == old["serial"],
            "Revision conflict: layout changed",
        )
        serial = old["serial"] + 1
        with NamedTemporaryFile(dir=store.root, delete=False) as handle:
            tmp = Path(handle.name)
        try:
            write_json(tmp, {"serial": serial, "layout": body["layout"]})
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
        return {"serial": serial}
