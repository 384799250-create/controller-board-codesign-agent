"""Only the explicit native/CAM, instrumentation and optional firmware inputs enter a snapshot."""

import zlib
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from . import bench, bench_report
from .production import need, read_json, sha
from .workflow_circuit import DESIGN, MANIFEST, source_names

IPC = "inputs/ipc356.ipc"
BIN = "inputs/firmware-merged.bin"
ELF = "inputs/firmware.elf"
SNAPSHOT = "sources.zip"


def pack(manifest, design, ipc, image, elf, destination):
    need((image is None) == (elf is None), "Supply both merged BIN and ELF")
    paths = {MANIFEST: manifest, DESIGN: design, IPC: ipc}
    if image is not None:
        paths.update({BIN: image, ELF: elf})
    inventory = read_json(manifest)
    dests = layout(inventory)
    for row in inventory["files"]:
        src = manifest.parent / row["path"]
        need(src.is_file() and sha(src) == row["sha256"], "Changed PCB input: " + row["role"])
        paths[dests[row["role"]]] = src
    with ZipFile(destination, "x") as archive:
        for name, path in sorted(paths.items()):
            need(0 < path.stat().st_size <= 12_000_000, "Unexpected snapshot input size")
            archive.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)


def layout(manifest):
    names = source_names(manifest)
    fixed = {DESIGN, MANIFEST, IPC, BIN, ELF}
    need(
        not {s.casefold() for s in names.values()} & {s.casefold() for s in fixed}, "Ambiguous bench input"
    )
    return names


def unpack(snapshot, root):
    need(snapshot.stat().st_size <= 30_000_000, "Oversized bench snapshot")
    try:
        with ZipFile(snapshot) as z:
            records = z.infolist()
            names = set(z.namelist())
            need(
                len(records) == len(names)
                and len(records) in (8, 10)
                and {MANIFEST, DESIGN, IPC} <= names
                and sum(v.file_size for v in records) <= 30_000_000
                and all(
                    v.compress_type == ZIP_DEFLATED
                    and not v.flag_bits & 1
                    and 0 < v.file_size <= 12_000_000
                    for v in records
                ),
                "Unexpected bench snapshot contents",
            )

            def take(name):
                p = root / name
                need(p.resolve().is_relative_to(root.resolve()) and not p.exists(), "Invalid bench entry")
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(z.read(name))
                return p

            manifest = take(MANIFEST)
            inputs = layout(read_json(manifest))
            expected = {MANIFEST, DESIGN, IPC, *inputs.values()}
            if BIN in names:
                expected.update({BIN, ELF})
            need(names == expected, "Incomplete or unexpected bench files")
            for name in sorted(names - {MANIFEST}):
                take(name)
            return (
                manifest,
                root / DESIGN,
                root / IPC,
                root / BIN if BIN in names else None,
                root / ELF if ELF in names else None,
            )
    except (BadZipFile, EOFError, KeyError, zlib.error, NotImplementedError) as exc:
        raise ValueError(f"Damaged or incomplete bench snapshot: {exc}") from exc


def replay(snapshot, *, recorded=None):
    with TemporaryDirectory(prefix="bench-check-") as tmp:
        args = unpack(snapshot, Path(tmp))
        if recorded is None:
            return bench.build(*args)
        return bench.derive(*args, recorded=recorded)


def prepare(manifest, design, ipc, image, elf, output):
    need(not output.exists(), "Bench output already exists")
    with TemporaryDirectory(prefix="bench-pack-") as tmp:
        archive = Path(tmp) / SNAPSHOT
        pack(manifest, design, ipc, image, elf, archive)
        report = replay(archive)
        artifacts = bench_report.files(report)
        output.mkdir(parents=True, exist_ok=False)
        for name, raw in artifacts.items():
            (output / name).write_bytes(raw)
        (output / SNAPSHOT).write_bytes(archive.read_bytes())
        return report


def verify(folder):
    report = replay(folder / SNAPSHOT)
    for name, raw in bench_report.files(report).items():
        need(sha(folder / name) == sha256(raw).hexdigest(), "Changed or incomplete bench output: " + name)
    return report


def receipt(r, *, verified=False):
    a = r["contact_audit"]
    return {
        "status": "plan_verified" if verified else "plan_prepared",
        "pcb_uuid": r["basis"]["pcb_uuid"],
        "plan_sha256": r["plan_sha256"],
        "pads": a["ipc_pads"],
        "vias": a["ipc_vias"],
        "probe_records": a["probe_records"],
        "steps": len(r["steps"]),
        "firmware_sha256": r["firmware"]["merged_sha256"] if r["firmware"] else None,
        "physical": "not_run",
        "approvals": "none",
    }
