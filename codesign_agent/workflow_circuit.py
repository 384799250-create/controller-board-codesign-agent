"""Versioned circuit evidence for the optional local engineering workflow."""

import json
import zlib
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from . import circuit
from .circuit_report import findings
from .production import dump, need, read_json, sha
from .transients import studies

STAGE = ("electrical", "局部电路分析", ["pcb"])
MANIFEST = "inputs/board/pcb-test-manifest.json"
DESIGN = "inputs/design.json"
ROLES = {"pcb_native", "pcb_netlist", "pcb_readback", "fabrication", "gerber"}


# Both reviewed exports use relative paths. Re-create the same layout in a new directory.
def source_names(manifest):
    names = {}
    for entry in manifest["files"]:
        raw = entry["path"]
        need(
            isinstance(raw, str)
            and raw
            and not raw.startswith(("/", "\\"))
            and ":" not in raw
            and "\\" not in raw,
            "Provide a portable relative PCB manifest",
        )
        parts = ["inputs", "board"]
        for piece in raw.split("/"):
            if piece == "..":
                need(len(parts) > 1, "PCB input leaves snapshot")
                parts.pop()
            else:
                need(piece not in ("", ".") and piece.rstrip(" .") == piece, "Invalid PCB input name")
                parts.append(piece)
        names[entry["role"]] = "/".join(parts)
    need(
        set(names) == ROLES
        and len(manifest["files"]) == len(ROLES)
        and len({s.casefold() for s in [MANIFEST, DESIGN, *names.values()]}) == len(ROLES) + 2,
        "Ambiguous PCB inputs",
    )
    return names


def read_manifest(raw):
    need(len(raw) < 2_000_000, "Oversized PCB manifest")
    return json.loads(raw.decode("utf-8-sig"))


def study_names(report):
    """Derive the expected set from the supported recipe, not supplied case IDs."""
    names = {
        "circuit-report.json",
        "version.log",
        "index.html",
        "circuit-report.md",
        "pcb/pcb-test-report.json",
        "pcb/pcb-test-report.md",
        "pcb/target-pcb.svg",
    }
    if "target-pcb.png" in report["pcb_files_sha256"]:
        names.add("pcb/target-pcb.png")
    for case in studies(report["basis"]):
        names.update(case.key + "/" + name for name in ("case.cir", "run.log", "curve.dat.gz"))
    return names


def pack(manifest, design, study, destination):
    """Evidence bundle only. No arbitrary adjacent contents, no executable."""
    src = read_json(manifest)
    report = read_json(study / "circuit-report.json")
    paths = {MANIFEST: manifest, DESIGN: design}
    inputs = source_names(src)
    for row in src["files"]:
        paths[inputs[row["role"]]] = manifest.parent / row["path"]
    paths.update({"study/" + rel: study / rel for rel in study_names(report)})
    need(not (study / "incomplete.json").exists(), "Incomplete circuit study")
    with ZipFile(destination, "x") as archive:
        for name, path in sorted(paths.items()):
            need(path.stat().st_size <= 12_000_000, "Oversized electrical evidence")
            archive.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)


@contextmanager
def checked_zip(path):
    """Apply the same size and member checks to the CLI, browser and offline reader."""
    try:
        need(path.stat().st_size <= 36_000_000, "Oversized electrical snapshot")
        with ZipFile(path) as archive:
            records = archive.infolist()
            names = {x.filename for x in records}
            need(
                len(records) == len(names) <= 60
                and {MANIFEST, DESIGN, "study/circuit-report.json"} <= names
                and sum(x.file_size for x in records) <= 35_000_000
                and all(0 < x.file_size <= 12_000_000 for x in records),
                "Unexpected electrical snapshot size",
            )
            need(
                all(x.compress_type == ZIP_DEFLATED and not x.flag_bits & 1 for x in records),
                "Unexpected electrical snapshot format",
            )
            yield archive
    except (BadZipFile, EOFError, KeyError, zlib.error, NotImplementedError) as exc:
        raise ValueError(f"Damaged or incomplete electrical snapshot: {exc}") from exc


def unpack(archive, root):
    """Use a fresh scratch directory and only extract the named proof files."""

    def take(name):
        p = root / name
        need(p.resolve().is_relative_to(root.resolve()) and not p.exists(), "Invalid electrical entry")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(archive.read(name))
        return p

    names = set(archive.namelist())
    manifest = take(MANIFEST)
    report = read_json(take("study/circuit-report.json"))
    expected = {MANIFEST, DESIGN, *source_names(read_json(manifest)).values()}
    expected.update("study/" + s for s in study_names(report))
    need(names == expected, "Incomplete or unexpected electrical snapshot files")
    for name in names - {MANIFEST, "study/circuit-report.json"}:
        take(name)
    return report


def replay(path):
    with TemporaryDirectory(prefix="workflow-circuit-") as tmp:
        root = Path(tmp)
        with checked_zip(path) as archive:
            unpack(archive, root)
        return circuit.verify(root / MANIFEST, root / DESIGN, root / "study")


def open_study(path):
    """Reconstruct the read-only browser data from all traces; never serve archived scripts."""
    from .circuit_report import payload

    with TemporaryDirectory(prefix="workflow-view-") as tmp:
        root = Path(tmp)
        with checked_zip(path) as archive:
            report = unpack(archive, root)
        curves = {}
        for case, row in zip(studies(report["basis"]), report["cases"], strict=True):
            actual, curve = circuit.analyze(
                case, root / "study" / case.key, report["tool"]["version"], None
            )
            need(dump(actual) == dump(row), "Inconsistent local circuit results")
            curves[case.key] = curve
        return payload(report, curves)


def identify(stage, base):
    proofs = stage["evidence"]
    need(
        len(proofs) == 3 and all(p["kind"] == "tool_execution" for p in proofs),
        "Missing circuit report, summary or replay bundle",
    )
    files = {Path(p["path"]).suffix: base / p["path"] for p in proofs}
    need(set(files) == {".json", ".md", ".zip"}, "Unexpected electrical evidence")
    return files


def describe(report):
    rows = report["cases"]
    risks = [c for c in rows if c["flags"]]
    blockers = [c["title"] + "：" + "；".join(findings(c)) for c in risks]
    return {
        "note": f"ngspice {report['tool']['version']} · {len(rows)} 个工况，{len(risks)} 个需复核。只分析本版局部电路，未执行实板测量。",
        "blockers": blockers,
        "status": "blocked" if risks else "completed",
    }


def bind(state, base, report):
    from .workflow import _document_pairs, test_scope

    rows = {s["id"]: s for s in state["stages"]}
    need(
        test_scope(state) == "target_pcb"
        and state["delivery"]["custom_pcb"]
        and all(rows[k]["status"] == "completed" for k in ("requirements", "solution", "circuit", "pcb")),
        "Complete the current target PCB before importing a circuit study",
    )
    b = report["basis"]
    designs = {
        p["sha256"]
        for key in ("requirements", "solution")
        for p, d in _document_pairs(rows[key], base)
        if "spec_version" in d
    }
    docs = [d for _, d in _document_pairs(rows["pcb"], base) if "pcb_test_version" in d]
    need(designs == {b["design_sha256"]}, "Circuit study design differs from the active workflow")
    need(
        len(docs) == 1
        and docs[0].get("status") == "pcb_connectivity_checks_passed"
        and docs[0].get("pcb_uuid") == b["pcb_uuid"]
        and docs[0].get("profile") == b["profile"]
        and docs[0].get("source_files_sha256") == b["source_files_sha256"]
        and docs[0]["native_consistency"]["networks"] == b["nets"]
        and docs[0]["cam_connectivity"]["status"] == "passed",
        "Circuit study belongs to another PCB revision",
    )


def check_content(z, report):
    """Match the snapshot content to the recorded board and solver inputs before displaying a summary."""
    basis = report["basis"]
    manifest = read_manifest(z.read(MANIFEST))
    inputs = source_names(manifest)
    need(
        set(z.namelist())
        == {"study/" + s for s in study_names(report)} | {DESIGN, MANIFEST, *inputs.values()},
        "Unexpected circuit input files",
    )
    need(
        {p["role"]: p["sha256"] for p in manifest["files"]} == basis["source_files_sha256"],
        "Circuit sources do not match the PCB manifest",
    )
    hashes = {
        DESIGN: basis["design_sha256"],
        MANIFEST: basis["manifest_sha256"],
        "study/version.log": report["tool"]["version_log_sha256"],
        **{inputs[role]: value for role, value in basis["source_files_sha256"].items()},
        **{"study/pcb/" + f: value for f, value in report["pcb_files_sha256"].items()},
    }
    for case in report["cases"]:
        need(
            set(case["files_sha256"]) == {"case.cir", "run.log", "curve.dat.gz"},
            "Missing proof for electrical case",
        )
        for f, digest in case["files_sha256"].items():
            hashes["study/" + case["id"] + "/" + f] = digest
    for name, digest in hashes.items():
        need(sha256(z.read(name)).hexdigest() == digest, "Circuit file changed: " + name)


def check_event(state, base, report):
    event = state["event"]
    if event["kind"] not in ("circuit_import", "circuit_run"):
        return
    need(
        event["stage"] == "electrical" and event["study_sha256"] == report["study_sha256"],
        "Circuit event refers to a different study",
    )
    if event["kind"] == "circuit_run":
        from datetime import datetime

        need(
            event["base_revision"] == state["revision"] - 1
            and event["solver_sha256"] == report["tool"]["executable_sha256"]
            and datetime.fromisoformat(event["started_at"]) <= datetime.fromisoformat(state["created_at"]),
            "Inconsistent local solver execution",
        )
        prior = read_json(base / "revisions" / f"{state['revision'] - 1:06d}.json")
        prev = next((r for r in prior["stages"] if r["id"] == "electrical"), None)
        same = False
        if prev and prev["evidence"]:
            proof = next(p for p in prev["evidence"] if p["path"].endswith(".json"))
            relative = Path(proof["path"])
            need(
                relative == Path("evidence") / (proof["sha256"] + ".json"),
                "Unexpected prior circuit identity",
            )
            path = (base / relative).resolve()
            need(
                path.is_relative_to((base / "evidence").resolve()) and sha(path) == proof["sha256"],
                "Prior circuit report changed",
            )
            same = read_json(path)["study_sha256"] == report["study_sha256"]
        need(same is event["same_study_as_previous"], "Inaccurate comparison with previous study")


def validate_stage(state, base, stage, checked):
    try:
        _validate_stage(state, base, stage, checked)
    except (
        AttributeError,
        ArithmeticError,
        IndexError,
        KeyError,
        TypeError,
        RecursionError,
        StopIteration,
    ) as exc:
        raise ValueError(f"Malformed circuit evidence: {exc}") from exc


def _validate_stage(state, base, stage, checked):
    if state["event"]["kind"] in ("circuit_import", "circuit_run"):
        need(stage["status"] in ("completed", "blocked"), "Missing active study for circuit event")
    if stage["status"] in ("not_applicable", "stale"):
        return
    if stage["status"] == "pending" and not stage["evidence"]:
        return
    files = identify(stage, base)
    key = ("electrical", tuple((p["path"], p["sha256"]) for p in stage["evidence"]))
    if key not in checked:
        report = read_json(files[".json"])
        need(
            report["schema"] == circuit.SCHEMA
            and sha256(dump({k: v for k, v in report.items() if k != "study_sha256"})).hexdigest()
            == report["study_sha256"],
            "Unexpected electrical report identity",
        )
        expected = list(studies(report["basis"]))
        need(
            len(report["cases"]) == len(expected)
            and all(
                all(dump(row[k]) == dump(v) for k, v in case.contract().items())
                for case, row in zip(expected, report["cases"])
            ),
            "Wrong circuit cases or conditions",
        )
        need(
            [r["id"] for r in report["cases"]] == [c.key for c in expected]
            and report["review"] == [c["id"] for c in report["cases"] if c["flags"]]
            and report["status"] == ("review_required" if report["review"] else "within_model_only"),
            "Missing electrical scenario or incorrect review status",
        )
        with checked_zip(files[".zip"]) as z:
            required = {"study/" + s for s in study_names(report)}
            need(required <= set(z.namelist()), "Missing circuit proof files")
            check_content(z, report)
            for ext in (".json", ".md"):
                k = "study/circuit-report" + ext
                need(
                    z.getinfo(k).file_size < 2_000_000 and z.read(k) == files[ext].read_bytes(),
                    "Circuit summary and replay bundle differ",
                )
        checked[key] = report
    report = checked[key]
    bind(state, base, report)
    check_event(state, base, report)
    expected = describe(report)
    need(
        stage["status"] == expected["status"] and stage["blockers"] == expected["blockers"],
        "Unresolved electrical findings or inconsistent gate",
    )


def import_circuit(store, manifest, design, study, revision):
    """Recheck existing evidence, never turn a reimport into a new solver execution."""
    old = store.load()
    need(old["revision"] == revision, "Revision conflict: reload before recording")
    study = Path(study).resolve()
    supplied = read_json(study / "circuit-report.json")
    bind(old, store.root, supplied)
    # Block repeated evidence even after temporarily switching scope or re-recording stages.
    for i in range(revision, 0, -1):
        event = read_json(store.root / "revisions" / f"{i:06d}.json")["event"]
        if event["kind"] in ("circuit_import", "circuit_run"):
            need(
                event["study_sha256"] != supplied["study_sha256"],
                "Existing circuit record cannot count as new analysis; use workflow run-circuit",
            )
    return _save_study(store, old, manifest, design, study, supplied)


def run_circuit(store, manifest, design, executable, output, revision):
    """Only this path actually launches ngspice. Compare the executing board before launch."""
    from .workflow import now

    old = store.load()
    need(old["revision"] == revision, "Revision conflict: reload before recording")
    started = now()
    report = circuit.run(
        manifest,
        design,
        executable,
        output,
        before_solve=lambda basis: bind(old, store.root, {"basis": basis}),
    )
    return _save_study(store, old, manifest, design, Path(output).resolve(), report, started)


def _save_study(store, old, manifest, design, study, supplied, started=None):
    from .workflow import affected_stages, now

    revision = old["revision"]
    with TemporaryDirectory(prefix="electrical-") as tmp:
        bundle = Path(tmp) / "circuit.zip"
        pack(Path(manifest).resolve(), Path(design).resolve(), study, bundle)
        report = replay(bundle)
        need(dump(supplied) == dump(report), "Study changed during import")
        bind(old, store.root, report)
        with store.lock:
            need(store.load() == old, "Revision conflict: reload before recording")
            state = deepcopy(old)
            row = next((r for r in state["stages"] if r["id"] == "electrical"), None)
            same = False
            if row and row["evidence"]:
                prior = read_json(identify(row, store.root)[".json"])
                same = prior["study_sha256"] == report["study_sha256"]
                need(not same or started, "Existing circuit record cannot count as new analysis")
            if row is None:
                row = {"id": "electrical"}
                state["stages"].append(row)
            files = [
                (study / "circuit-report.json", "电路输入、工况与逐项结果"),
                (study / "circuit-report.md", "读数、工程边界与实板测点"),
                (bundle, "离线证据包 · 本版输入、波形、日志和报告"),
            ]
            proofs = [
                {"path": str(p), "description": text, "kind": "tool_execution", "sha256": sha(p)}
                for p, text in files
            ]
            row.update(
                **describe(report), evidence=store._copy_evidence(proofs, Path(tmp)), stale_reason=""
            )
            if state["workflow_version"] not in ("0.4", "0.5", "0.6"):
                state["workflow_version"] = "0.3"
            affected = affected_stages(state, {"electrical"}) - {"electrical"}
            changed = []
            for stage in state["stages"]:
                if stage["id"] in affected and stage["status"] in (
                    "completed",
                    "awaiting_user",
                    "in_progress",
                ):
                    stage.update(
                        status="stale", stale_reason="本版电路分析已更新，需重新核对受影响的放行结论。"
                    )
                    changed.append(stage["id"])
            state.update(
                revision=revision + 1,
                created_at=now(),
                event={
                    "kind": "circuit_run" if started else "circuit_import",
                    **(
                        {
                            "started_at": started,
                            "base_revision": revision,
                            "same_study_as_previous": same,
                            "solver_sha256": report["tool"]["executable_sha256"],
                        }
                        if started
                        else {}
                    ),
                    "stage": "electrical",
                    "note": (
                        ("重新求解（结果相同）。" if same else "执行新求解。")
                        if started
                        else "导入并复核。"
                    )
                    + row["note"],
                    "affected": changed,
                    "study_sha256": report["study_sha256"],
                },
            )
            return store._save(state)


def current(state):
    row = next((r for r in state["stages"] if r["id"] == "electrical"), None)
    need(row and row["status"] in ("completed", "blocked"), "No current electrical study to replay")
    return row


def check_stored(store, revision=None):
    state = store.load(revision)
    row = current(state)
    report = replay(identify(row, store.root)[".zip"])
    bind(state, store.root, report)
    return dict(revision=state["revision"], **circuit.receipt(report, replay=True))
