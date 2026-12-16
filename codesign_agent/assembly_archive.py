"""Portable assembly source set. Never include a firmware image or unlisted review files."""

import re
import zlib
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from . import assembly, bench_archive, production
from .production import dump, need, read_json, sha

SNAPSHOT = "assembly-inputs.zip"
FIXED = ("board.zip", "bom.tsv", "placement.tsv", "review/review.json", "review/production-report.json")


def additional(review):
    need(review["baseline"] and review["evidence"] == [], "Expected a baseline without external records")
    names = []
    for parent, prefix in ((review, "payload"), (review["baseline"], "baseline")):
        for row in parent["candidate"]["files"]:
            name = row["path"]
            need(
                name == f"{prefix}/{row['id']}/{row['name']}"
                and re.fullmatch(r"[a-zA-Z0-9_-]+", row["id"])
                and re.fullmatch(r"[a-zA-Z0-9_-]+\.[a-zA-Z0-9]+", row["name"]),
                "Unexpected review file layout",
            )
            names.append("review/" + name)
    need(
        len(names) in (18, 30) and len({n.casefold() for n in names}) == len(names),
        "Duplicate or incomplete assembly file list",
    )
    return set(names)


def pack(manifest, design, ipc, bom, cpl, review, production_report, destination):
    with TemporaryDirectory(prefix="assembly-inputs-") as directory:
        board = Path(directory) / "board.zip"
        bench_archive.pack(manifest, design, ipc, None, None, board)
        paths = dict(zip(FIXED, (board, bom, cpl, review, production_report), strict=True))
        for name in additional(read_json(review)):
            paths[name] = production.file_path(review.parent, name.removeprefix("review/"))
        with ZipFile(destination, "x") as archive:
            for name, path in sorted(paths.items()):
                need(0 < path.stat().st_size <= 5_000_000, "Unexpected assembly input size")
                archive.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)


def unpack(snapshot, root):
    need(snapshot.stat().st_size <= 12_000_000, "Oversized assembly package")
    try:
        with ZipFile(snapshot) as z:
            names = set(z.namelist())
            rows = z.infolist()
            need(
                set(FIXED) <= names
                and len(names) == len(rows)
                and len(rows) in (23, 35)
                and sum(r.file_size for r in rows) <= 15_000_000
                and all(
                    0 < r.file_size <= 5_000_000 and r.compress_type == ZIP_DEFLATED and not r.flag_bits & 1
                    for r in rows
                ),
                "Unexpected assembly package contents",
            )

            def take(name):
                path = root / name
                need(
                    path.resolve().is_relative_to(root.resolve()) and not path.exists(),
                    "Invalid assembly entry",
                )
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(name))
                return path

            board, bom, cpl, review, production_report = map(take, FIXED)
            other = additional(read_json(review))
            need(names == set(FIXED) | other, "Unexpected or missing review file")
            for name in sorted(other):
                take(name)
            manifest, design, ipc, image, elf = bench_archive.unpack(board, root / "board")
            need(image is None and elf is None, "Assembly inputs should not include firmware")
            return manifest, design, ipc, bom, cpl, review, production_report
    except (BadZipFile, EOFError, KeyError, zlib.error, NotImplementedError) as error:
        raise ValueError(f"Damaged assembly package: {error}") from error


def replay(path):
    with TemporaryDirectory(prefix="assembly-check-") as directory:
        return assembly.inspect(*unpack(path, Path(directory)))


def read_bound(path, report):
    """Cheap read-only binding. Import and explicit verification always run the full geometry."""
    need(
        report["schema"] == assembly.SCHEMA
        and report["assembly_sha256"]
        == sha256(dump({k: v for k, v in report.items() if k != "assembly_sha256"})).hexdigest(),
        "Assembly record fingerprint mismatch",
    )
    with TemporaryDirectory(prefix="assembly-bind-") as directory:
        manifest, design, ipc, bom, cpl, review, production_report = unpack(path, Path(directory))
        inputs = {
            "ipc": ipc,
            "native_bom": bom,
            "native_cpl": cpl,
            "review": review,
            "production": production_report,
        }
        basis = report["basis"]
        inventory = read_json(manifest)
        need(
            sha(design) == basis["design_sha256"]
            and sha(manifest) == basis["manifest_sha256"]
            and read_json(design)["project"]["id"] == report["project"]
            and {s["role"]: sha(manifest.parent / s["path"]) for s in inventory["files"]}
            == basis["source_files_sha256"]
            and {k: sha(p) for k, p in inputs.items()} == report["inputs"]
            and report["review"]
            == read_json(production_report)
            == production.check(read_json(review), review.parent),
            "Assembly source basis or manufacturing candidate differs",
        )


def prepare(manifest, design, ipc, bom, cpl, review, production_report, output):
    from . import assembly_report

    need(not output.exists(), "Use a new assembly output folder")
    with TemporaryDirectory(prefix="assembly-create-") as directory:
        path = Path(directory) / SNAPSHOT
        pack(manifest, design, ipc, bom, cpl, review, production_report, path)
        report = replay(path)
        exports = assembly_report.files(report)
        output.mkdir(parents=True, exist_ok=False)
        for name, raw in exports.items():
            (output / name).write_bytes(raw)
        (output / SNAPSHOT).write_bytes(path.read_bytes())
        return report


def verify(folder):
    from . import assembly_report

    report = replay(folder / SNAPSHOT)
    for name, raw in assembly_report.files(report).items():
        need((folder / name).read_bytes() == raw, "Assembly export mismatch: " + name)
    return report
