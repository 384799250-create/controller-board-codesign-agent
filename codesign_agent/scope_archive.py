"""Immutable, bounded trace bundles. Board inputs live in the matching bench package."""

import json
import zlib
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from . import bench_archive, scope
from .production import need, read_json
from .scope_csv import MAX_BYTES
from .scope_replay import convert, scenario

NAME = "capture.zip"
REPORT = "scope.json"
LIMITS = {
    "trace.csv": MAX_BYTES,
    "wiring.txt": 128000,
    "curve.dat.gz": 5000000,
    "study.json": 2000000,
    REPORT: 128000,
}
ALLOWED = ({"trace.csv"}, {"trace.csv", "wiring.txt"}, {"trace.csv", "curve.dat.gz", "study.json"})


def bounded(path, kind):
    need(path.is_file() and 0 < path.stat().st_size <= LIMITS[kind], "Missing or oversized " + kind)
    return path.read_bytes()


def encoded(report):
    return (json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


def save(plan, meta, files, output):
    need(not output.exists(), "Use a new capture folder for each attempt")
    report = scope.analyze(plan, meta, files)
    output.mkdir(parents=True, exist_ok=False)
    raw = encoded(report)
    with ZipFile(output / NAME, "x") as archive:
        for name, body in sorted({REPORT: raw, **files}.items()):
            archive.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED)
    (output / REPORT).write_bytes(raw)
    (output / "trace.csv").write_bytes(files["trace.csv"])
    return report


def capture(plan_path, meta, csv, wiring, output):
    plan = bench_archive.verify(plan_path)
    need(meta["source"] in ("scope", "fixture"), "For simulated captures use scope replay")
    files = {"trace.csv": bounded(csv, "trace.csv")}
    if wiring:
        files["wiring.txt"] = bounded(wiring, "wiring.txt")
    return save(plan, meta, files, output)


def replay(plan, study_path, key, output):
    study = read_json(study_path / "circuit-report.json")
    scenario(plan, study, key)
    compressed = bounded(study_path / key / "curve.dat.gz", "curve.dat.gz")
    meta, csv = convert(plan, study, key, compressed)
    files = {"trace.csv": csv, "curve.dat.gz": compressed, "study.json": encoded(study)}
    return save(plan, meta, files, output)


def contents(path):
    need(path.stat().st_size <= 26000000, "Oversized trace bundle")
    try:
        with ZipFile(path) as z:
            names = z.namelist()
            need(
                len(set(names)) == len(names)
                and REPORT in names
                and set(names) - {REPORT} in ALLOWED
                and all(
                    f.compress_type == ZIP_DEFLATED
                    and not f.flag_bits & 1
                    and 0 < f.file_size <= LIMITS[f.filename]
                    for f in z.infolist()
                ),
                "Unexpected trace bundle entries",
            )
            return {k: z.read(k) for k in names}
    except (BadZipFile, zlib.error, NotImplementedError, EOFError) as error:
        raise ValueError(f"Damaged trace bundle: {error}") from error


def verify_bundle(plan, path):
    from .__main__ import _object

    files = contents(path)
    body = files.pop(REPORT)
    record = json.loads(body.decode("utf-8"), object_pairs_hook=_object)
    need(
        isinstance(record, dict) and record.get("board") == scope.identity(plan),
        "Capture belongs to another PCB, firmware or plan",
    )
    report = scope.analyze(plan, record["acquisition"], files)
    need(body == encoded(report), "Trace results differ from the captured samples")
    return report, files


def verify(plan, folder):
    report, files = verify_bundle(plan, folder / NAME)
    need(
        bounded(folder / REPORT, REPORT) == encoded(report)
        and bounded(folder / "trace.csv", "trace.csv") == files["trace.csv"],
        "Changed external trace or report",
    )
    return report


def receipt(report):
    return {
        **{
            k: report[k]
            for k in (
                "capture_sha256",
                "board",
                "screening",
                "issues",
                "flags",
                "observation",
                "physical_acceptance",
                "approvals",
            )
        },
        "source": report["acquisition"]["source"],
        "step": report["acquisition"]["step"],
        "samples": report["sampling"]["samples"],
        "metrics": report["metrics"],
    }
