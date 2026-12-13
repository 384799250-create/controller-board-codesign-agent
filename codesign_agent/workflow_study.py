"""Read-only local waveform routes. Never return an imported HTML or SVG page."""

from hashlib import sha256
from pathlib import Path

from .circuit_report import names, page
from .production import need, read_json
from .workflow_circuit import checked_zip, current, identify, open_study

TEXT = "text/plain; charset=utf-8"
DATA = "application/octet-stream"


def view(store, revision):
    state = store.load(revision)
    row = current(state)
    files = identify(row, store.root)
    report = read_json(files[".json"])
    title, _ = names(report)
    latest = read_json(store.root / "HEAD.json")["revision"]
    label = "历史快照" if latest != revision else "工程快照"
    nav = (
        f'<nav data-revision="{revision}"><a href="/?revision={revision}&amp;stage=electrical">← 返回开发流程</a>'
        f"<span>{label} v{revision} · 嘉立创 PCB {report['basis']['pcb_uuid']}</span></nav>"
        '<p id="load-status" class="note" role="status">正在核对本版工况与波形…</p>'
    )
    paths = {
        Path(p["path"]).suffix: f"/artifact/{revision}/electrical/{i}"
        for i, p in enumerate(row["evidence"])
    }
    links = (
        f'<a href="{paths[".json"]}">完整记录</a>'
        f'<a href="{paths[".zip"]}" download="v{revision}-circuit.zip">下载离线包（含铜层图）</a>'
    )
    return page(
        title,
        "局部分析 · 用户、制造与实板分别验收",
        attributes=f' class="loading" data-key="{report["study_sha256"]}"',
        navigation=nav,
        links=links,
        style='<link rel="stylesheet" href="/circuit.css"><link rel="stylesheet" href="/workflow-study.css">',
        script='<script type="module" src="/workflow-study.js"></script>',
    )


def data(store, revision):
    state = store.load(revision)
    row = current(state)
    result = open_study(identify(row, store.root)[".zip"])
    return dict(revision=revision, **result)


def sample(store, revision, case, filename):
    row = current(store.load(revision))
    need(filename in ("case.cir", "run.log", "curve.dat.gz"), "Unknown circuit file")
    files = identify(row, store.root)
    report = read_json(files[".json"])
    entry = next((r for r in report["cases"] if r["id"] == case), None)
    need(entry, "Unknown circuit case")
    with checked_zip(files[".zip"]) as z:
        body = z.read(f"study/{case}/{filename}")
    need(sha256(body).hexdigest() == entry["files_sha256"][filename], "Circuit file changed")
    return body, DATA if filename.endswith(".gz") else TEXT
