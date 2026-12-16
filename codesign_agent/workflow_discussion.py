"""Local asynchronous messages, separate from engineering records and approvals."""

from pathlib import Path
from tempfile import NamedTemporaryFile

from .production import fields, need, read_json, string, write_json
from .workflow import now
from .workflow_canvas import _writer, view


def topics(snap):
    result = {"global": "项目全局"}
    for row in snap["stages"]:
        if row["status"] != "not_applicable":
            result["flow:" + row["id"]] = row["title"]
    pcb = snap["board"]
    purchased = snap["state"]["delivery"]["purchased"]
    if pcb:
        for contacts in pcb["nets"].values():
            for pin in contacts:
                ref = pin.split(".")[0]
                result["hardware:" + ref] = (
                    ref + " · " + pcb["parts"].get(ref, {}).get("mpn", ref)
                )
        if pcb.get("harness"):
            result["hardware:host"] = next(
                (p["model"] for p in purchased if p["id"] == "controller"), "采购主控板"
            )
    else:
        for index, part in enumerate(purchased):
            result[f"hardware:buy{index}"] = part["model"]
    return result


def _path(store, revision):
    need(type(revision) is int and revision > 0, "Invalid discussion revision")
    return store.root / f"discussion-{revision:06d}.json"


def messages(store, revision):
    path = _path(store, revision)
    if not path.exists():
        return []
    rows = read_json(path)
    need(isinstance(rows, list), "Invalid discussion")
    for number, row in enumerate(rows, 1):
        fields(
            row,
            ["id", "topic", "label", "role", "text", "time", "reply_to"],
            "discussion message",
        )
        need(row["id"] == number and row["role"] in ("user", "host"), "Invalid message")
        for key in ("topic", "label", "text", "time"):
            string(row[key], key)
    return rows


def post(store, body, *, host=False):
    fields(body, ["revision", "topic", "text", "after", "reply_to"], "discussion")
    rev = body["revision"]
    path = _path(store, rev)
    string(body["text"], "message")
    string(body["topic"], "topic")
    need(len(body["text"]) <= 5000, "Message too long")
    need(type(body["after"]) is int, "Invalid conversation cursor")
    snapshot = view(store, rev)
    labels = topics(snapshot)
    topic = body["topic"]
    need(topic in labels, "Unknown project node")
    with store.lock, _writer(store.root):
        need(
            read_json(store.root / "HEAD.json")["revision"] == rev,
            "Revision conflict: historical discussion",
        )
        rows = messages(store, rev)
        thread = [row for row in rows if row["topic"] == topic]
        need(
            body["after"] == (thread[-1]["id"] if thread else 0),
            "Revision conflict: read latest messages",
        )
        reply = body["reply_to"]
        if host:
            need(
                type(reply) is int
                and any(r["id"] == reply and r["role"] == "user" for r in thread)
                and not any(r["reply_to"] == reply for r in thread),
                "Unknown or answered question",
            )
        else:
            need(reply is None, "Only a host can post a reply")
        rows.append(
            {
                "id": len(rows) + 1,
                "topic": topic,
                "label": labels[topic],
                "role": "host" if host else "user",
                "text": body["text"].strip(),
                "time": now(),
                "reply_to": reply,
            }
        )
        with NamedTemporaryFile(dir=store.root, delete=False) as handle:
            tmp = Path(handle.name)
        try:
            write_json(tmp, rows)
            need(tmp.stat().st_size <= 2_000_000, "本版讨论记录已达容量上限")
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return rows


def inbox(store, revision=None):
    state = store.load(revision)
    rev = state["revision"]
    rows = messages(store, rev)
    answered = {row["reply_to"] for row in rows}
    return {
        "project": state["project"],
        "revision": rev,
        "messages": rows,
        "pending": [
            row["id"]
            for row in rows
            if row["role"] == "user" and row["id"] not in answered
        ],
    }
