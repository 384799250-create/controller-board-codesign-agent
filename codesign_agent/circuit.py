"""Local ngspice batch runner + offline numerical replay for actual JLCEDA boards."""

import gzip
import hashlib
import math
import re
import subprocess
import tempfile
import zlib
from pathlib import Path
from zipfile import BadZipFile

from .circuit_basis import inputs
from .production import dump, need, read_json, sha, write_json
from .transients import deck, evaluate, studies

SCHEMA = "pcb-circuit-v1"
LOG_ERROR = re.compile(
    r"error|warning|fatal|failure|failed|singular|aborted|interrupted|timestep too small|no such vector|not converged",
    re.IGNORECASE,
)


def version(log):
    m = re.search(r"\bngspice-([0-9]+(?:\.[0-9]+)*)\s*:", log)
    need(m and not LOG_ERROR.search(log), "Cannot verify ngspice version")
    return m[1]


def validate_log(case, log, rows, release):
    need(not LOG_ERROR.search(log), "ngspice reported a problem: " + case.key)
    need(
        "circuit: jlceda local circuit: " + case.key + "\n" in log.lower()
        and re.findall(r"No\. of Data Rows\s*:\s*(\d+)", log) == [str(rows)]
        and "ngspice-" + release + " done" in log
        and re.search(r"TEMP = 25\.0+ and", log),
        "Missing or inconsistent ngspice completion evidence: " + case.key,
    )


def parse_curve(case, data):
    text = data.decode("ascii").splitlines()
    need(
        2 < len(text) <= 40001 and text[0].split() == ["time", *(f"v({n})" for n in case.vectors)],
        "Wrong transient trace header or size: " + case.key,
    )
    curve = []
    for line in text[1:]:
        row = tuple(map(float, line.split()))
        need(len(row) == len(case.vectors) + 1 and all(map(math.isfinite, row)), "Invalid transient sample")
        if curve:
            need(0 < row[0] - curve[-1][0] <= case.step * 1.00001, "Missing or unordered samples")
        curve.append(row)
    need(
        curve[0][0] == 0 and math.isclose(curve[-1][0], case.stop, rel_tol=1e-10),
        "Missing DC or truncated transient result",
    )
    return curve


def execute(exe, args, folder, name):
    """No shell, startup file, network endpoint or imported .control text."""
    try:
        process = subprocess.run(
            [str(exe), *args],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
            check=False,
        )
    except subprocess.TimeoutExpired as ex:
        (folder / name).write_bytes(ex.stdout or b"")
        raise ValueError(f"ngspice timed out in {folder.name}") from ex
    (folder / name).write_bytes(process.stdout)
    need(process.returncode == 0, f"ngspice failed in {folder.name} (exit {process.returncode})")
    return read_log(folder / name)


def read_log(path):
    need(path.stat().st_size <= 256000, "Oversized ngspice log")
    return path.read_bytes().decode("utf-8", errors="replace").replace("\r", "")


def analyze(case, folder, release, exe):
    source, log, trace = (folder / name for name in ("case.cir", "run.log", "curve.dat.gz"))
    body = deck(case).encode("ascii")
    if exe:
        folder.mkdir()
        source.write_bytes(body)
        execute(exe, ["-n", "-b", source.name], folder, log.name)
        need(not LOG_ERROR.search(read_log(log)), "ngspice reported a problem: " + case.key)
        raw = folder / "curve.dat"
        need(raw.is_file() and 0 < raw.stat().st_size < 5_000_000, "Missing or oversized waveform")
        trace.write_bytes(gzip.compress(raw.read_bytes(), compresslevel=6, mtime=0))
        raw.unlink()
    need(source.read_bytes() == body, "SPICE input differs from actual PCB recipe: " + case.key)
    need(trace.stat().st_size < 5_000_000, "Oversized compressed waveform")
    try:
        with gzip.open(trace, "rb") as f:
            data = f.read(5_000_000)
    except (zlib.error, EOFError, gzip.BadGzipFile) as exc:
        raise ValueError(f"Corrupt waveform: {case.key}") from exc
    need(len(data) < 5_000_000, "Oversized waveform")
    curve = parse_curve(case, data)
    validate_log(case, read_log(log), len(curve), release)
    result = evaluate(case, curve)
    result["files_sha256"] = {p.name: sha(p) for p in (source, log, trace)}
    return result, curve


def pcb_outputs(folder):
    """Fingerprint rendered sidecars; PNG previews are optional when Pillow is unavailable."""
    outputs = {}
    for name in ("pcb-test-report.json", "pcb-test-report.md", "target-pcb.svg", "target-pcb.png"):
        path = folder / "pcb" / name
        if name.endswith(".png") and not path.exists():
            continue
        outputs[name] = sha(path)
    return outputs


def evidence(basis, folder, executable=None):
    """A replay re-derives every case, metric, flag and visual, without executing the archived files."""
    from .circuit_report import describe, html, markdown

    if executable:
        exe = Path(executable).resolve(strict=True)
        need(exe.is_file(), "ngspice executable required")
        tool_hash = sha(exe)
        text = execute(exe, ["-n", "-v"], folder, "version.log")
    else:
        exe = None
        tool_hash = read_json(folder / "circuit-report.json")["tool"]["executable_sha256"]
        need(
            isinstance(tool_hash, str) and re.fullmatch("[a-f0-9]{64}", tool_hash),
            "Invalid recorded ngspice hash",
        )
        text = read_log(folder / "version.log")
    release = version(text)
    cases, curves = [], {}
    for case in studies(basis):
        result, curve = analyze(case, folder / case.key, release, exe)
        cases.append(result)
        curves[case.key] = curve
    if exe:
        need(sha(exe) == tool_hash, "Changed ngspice executable")
    review = [c["id"] for c in cases if c["flags"]]
    report = {
        "schema": SCHEMA,
        "status": "review_required" if review else "within_model_only",
        "scope": "local_rc_transients",
        "basis": basis,
        "tool": {
            "name": "ngspice",
            "version": release,
            "version_log_sha256": sha(folder / "version.log"),
            "executable_sha256": tool_hash,
        },
        "cases": cases,
        "review": review,
        "notes": describe(basis),
        "pcb_files_sha256": pcb_outputs(folder),
        "decisions": {
            "user_acceptance": "pending",
            "physical": "not_run",
            "manufacturing_approval": "not_granted",
            "whole_board_simulation": "not_performed",
            "digital_simulation": "separate",
        },
    }
    report["study_sha256"] = hashlib.sha256(dump(report)).hexdigest()
    outputs = {"index.html": html(report, curves), "circuit-report.md": markdown(report)}
    for name, value in outputs.items():
        path = folder / name
        if exe:
            path.write_bytes(value.encode("utf-8"))
        else:
            need(path.read_bytes() == value.encode("utf-8"), "Changed circuit summary: " + name)
    if exe:
        write_json(folder / "circuit-report.json", report)
    else:
        need(
            dump(read_json(folder / "circuit-report.json")) == dump(report),
            "Changed electrical result or design",
        )
    return report


def run(manifest, design, executable, output, *, before_solve=None):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    try:
        basis = inputs(manifest, design, output / "pcb")
        if before_solve:
            before_solve(basis)
        return evidence(basis, output, executable)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ImportError,
        ArithmeticError,
        IndexError,
        StopIteration,
        BadZipFile,
    ) as error:
        write_json(output / "incomplete.json", {"status": "incomplete", "error": str(error)})
        raise


def verify(manifest, design, folder):
    folder = Path(folder)
    need(not (folder / "incomplete.json").exists(), "Incomplete circuit study")
    with tempfile.TemporaryDirectory() as td:
        basis = inputs(manifest, design, Path(td) / "pcb")
        saved = read_json(folder / "pcb/pcb-test-report.json")
        need(
            dump(saved) == dump(read_json(Path(td) / "pcb/pcb-test-report.json")), "Changed PCB cross-check"
        )
        for name in ("pcb-test-report.md", "target-pcb.svg"):
            need(
                (folder / "pcb" / name).read_text(encoding="utf-8")
                == (Path(td) / "pcb" / name).read_text(encoding="utf-8"),
                "Changed PCB view: " + name,
            )
    return evidence(basis, folder)


def receipt(report, *, replay):
    return {
        "status": "waveforms_verified" if replay else "analysis_completed",
        "screening": report["status"],
        "pcb_uuid": report["basis"]["pcb_uuid"],
        "study_sha256": report["study_sha256"],
        "cases": len(report["cases"]),
        "review": report["review"],
        "decisions": report["decisions"],
    }
