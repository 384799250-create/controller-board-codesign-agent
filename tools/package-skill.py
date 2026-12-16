"""Build a portable Skill folder and optional ZIP from explicit project resources."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_tree(source, destination, suffixes):
    for path in sorted(source.rglob("*")):
        if (path.is_file() and (path.suffix in suffixes or path.name in {"LICENSE", ".gitignore"})
                and not {"__pycache__", ".pio", "build", "CMakeFiles"}.intersection(path.relative_to(source).parts)):
            target = destination / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def copy_temperature(runtime):
    """Ship only hash-listed replay evidence, never the surrounding work or toolchains."""
    folder = Path("artifacts/behavior/2026-12-13-devkit-temperature")
    source = ROOT / folder
    manifest = source / "SHA256.json"
    hashes = json.loads(manifest.read_text(encoding="utf-8"))
    target = runtime / folder
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(manifest, target / manifest.name)
    allowed = {"schematic", "hardware-only-75mm", "initial", "revision", "app48", "app49",
               "checks", "manufacturing", "reproduction"}
    for name in hashes["portable"]:
        rel = Path(name)
        if (rel.is_absolute() or ".." in rel.parts or not rel.parts or rel.as_posix() != name
                or (rel.parts[0] not in allowed and name not in ("sources.json", "README.md"))
                or {".pio", "__pycache__", "build", "evidence", "work"}.intersection(rel.parts)):
            raise ValueError(f"Unexpected temperature replay entry: {name}")
        src = source / rel
        if not src.resolve().is_relative_to(source) or sha256(src) != hashes["files_sha256"].get(name):
            raise ValueError(f"Temperature replay input changed: {name}")
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)


def copy_circuit(runtime):
    """No executable, model library, external data sheet or solver installation."""
    folder = Path("artifacts/behavior/2026-12-13-pcb-electrical")
    source = ROOT / folder
    manifest = source / "SHA256.json"
    hashes = json.loads(manifest.read_text(encoding="utf-8"))["files_sha256"]
    allowed = {"README.md", "sources.json"}
    for board in ("en", "kit"):
        report = json.loads((source / board / "circuit-report.json").read_text(encoding="utf-8"))
        allowed.update(board + "/" + key for key in ("index.html", "version.log", "circuit-report.json",
                    "circuit-report.md","pcb/pcb-test-report.json","pcb/pcb-test-report.md",
                    "pcb/target-pcb.png","pcb/target-pcb.svg"))
        for case in report["cases"]:
            if not case["id"].isascii() or not case["id"].replace("-", "").isalnum():
                raise ValueError("Invalid circuit case")
            allowed.update(f"{board}/{case['id']}/{key}" for key in ("case.cir", "run.log", "curve.dat.gz"))
    allowed.update("calibration/" + name for name in ("rc-case.cir", "bad-case.cir", "rc-run.log",
                                                     "bad-run.log", "rc-curve.dat.gz", "results.json"))
    if set(hashes) != allowed:
        raise ValueError("Unexpected electrical archive entries")
    for name in sorted(allowed | {"SHA256.json"}):
        src = source / name
        if not src.resolve().is_relative_to(source) or (name in hashes and sha256(src) != hashes[name]):
            raise ValueError("Electrical evidence changed: " + name)
        dest = runtime / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)


def copy_revision_flow(runtime, revision):
    """Include just the reviewed board records needed by native-revision/workflow.py."""
    source = ROOT / revision
    inventory = source / "SHA256SUMS"
    if sha256(inventory) != "992f2f0edc82d50ab4445f7a2679b77765fd06ea753bc685faa0ff85b1e2b149":
        raise ValueError("Check updated native-revision inventory before releasing the example")
    hashes = {name: key for key, name in (line.split("  ", 1) for line in
              inventory.read_text(encoding="utf-8").splitlines())}
    review = "manufacturing/review/"
    names = {"change-report.json", "revision-report.json", "exports/schematic.png",
             "exports/bom-utf8.tsv", "manufacturing/cam-delta.json",
             review + "review.json", review + "production-report.json"}
    entries = json.loads((source / review / "review.json").read_text(encoding="utf-8"))
    for candidate in (entries, entries["baseline"]):
        names.update(review + item["path"] for item in candidate["candidate"]["files"])
    names.add("pcb/release/ipc356.ipc")
    if len(names) != 38:
        raise ValueError("Unexpected engineering review inputs")
    for name in sorted(names):
        src = source / name
        if name not in hashes or not src.resolve().is_relative_to(source) or sha256(src) != hashes[name]:
            raise ValueError("Revision workflow input changed: " + name)
        dest = runtime / revision / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)


def package(output, archive=None):
    output = output.resolve()
    archive = archive.resolve() if archive else None
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    if archive and (archive.exists() or archive == output or output in archive.parents):
        raise ValueError("Archive must be a new file outside the output folder")
    index = json.loads((ROOT / "codesign_agent/catalog/verification-cases.json").read_text(encoding="utf-8"))
    # Check historical evidence before producing a bundle that cites it.
    for case in index["cases"]:
        source = (ROOT / case["report"]).resolve()
        if not source.is_relative_to(ROOT) or sha256(source) != case["sha256"]:
            raise ValueError(f"Historical evidence missing or changed: {case['report']}")
    base_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip())
    output.mkdir(parents=True)
    copy_tree(ROOT / "skills/controller-board-codesign", output, {".md", ".yaml", ".py"})
    runtime = output / "runtime"
    copy_tree(ROOT / "codesign_agent", runtime / "codesign_agent", {".py", ".json", ".js", ".html", ".css"})
    shutil.copyfile(ROOT / "codesign_agent/web/studio-licenses.txt",runtime / "codesign_agent/web/studio-licenses.txt")
    (runtime / "docs").mkdir(parents=True)
    for name in ("specification.md", "jlc-delivery.md", "architecture.md", "scope.md", "acceptance.md", "module-selection.md", "runtime-matching.md", "schematic-generation.md", "changes.md", "pcb-delivery.md", "production-review.md", "simulation.md", "pcb-testing.md", "workflow-web.md", "hardware-delivery.md"):
        shutil.copyfile(ROOT / "docs" / name, runtime / "docs" / name)
    copy_tree(ROOT / "docs/verification", runtime / "docs/verification", {".md"})
    copy_tree(ROOT / "examples", runtime / "examples", {".md", ".json", ".py", ".c", ".h", ".ini", ".defaults", ".csv", ".txt", ".projbuild", ".patch", ".gitignore", ".js", ".cjs", ".wasm", ".toml"})
    # Only these explicit acceptance snapshots carry target binaries and the
    # complete native JLCEDA project. The revision replay also needs the old
    # native files and three small editor readbacks, never the build cache.
    for case in (Path("examples/behavior/mixed-controller/simulation/ready"),
                 Path("examples/behavior/mixed-controller/pcb-test/ready"),
                 Path("examples/behavior/native-revision/ready"),
                 Path("examples/workflow-project/ready")):
        copy_tree(ROOT / case, runtime / case, {".bin", ".elf", ".eprj3", ".esch2", ".ecfg", ".epcb2", ".epan2", ".enet", ".tsv", ".zip", ".svg", ".png"})
    expansion = Path("examples/behavior/devkit-temperature/ready")
    copy_tree(ROOT / expansion, runtime / expansion, {".bin", ".elf", ".eprj3", ".esch2", ".ecfg",
                                                       ".epcb2", ".epan2", ".enet", ".tsv", ".zip", ".png", ".ipc"})
    copy_temperature(runtime)
    copy_circuit(runtime)
    revision = Path("artifacts/behavior/2026-12-13-native-revision")
    for item in ("readback-006-before-sch.json", "readback-026-reopened-sch.json",
                 "readback-027-reopened-pcb.json"):
        target = runtime / revision / item
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / revision / item, target)
    copy_revision_flow(runtime, revision)
    source = revision / "source-project"
    copy_tree(ROOT / source, runtime / source, {".eprj3", ".esch2", ".ecfg", ".epcb2", ".epan2", ".md"})
    repair = runtime / "tools/cli-probe/normalize-pcb-config.py"
    repair.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "tools/cli-probe/normalize-pcb-config.py", repair)
    for case in index["cases"]:
        target = runtime / case["report"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / case["report"], target)
    files = {p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob("*")) if p.is_file()}
    manifest = {"skill": "controller-board-codesign", "package_version": "0.22",
                "core_base_commit": base_commit, "source_worktree_modified": dirty,
                "identity_note": "Base commit identifies source history; file hashes identify actual packaged bytes, including uncommitted changes. Manifest excludes itself.",
                "historical_evidence": "Referenced generation reports and bounded replay inputs included; full logs and manufacturing history remain in repository.",
                "files_sha256": files}
    (output / "package-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if archive:
        archive.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(output.rglob("*")):
                if path.is_file():
                    bundle.write(path, "controller-board-codesign/" + path.relative_to(output).as_posix())
    return {"output": str(output), "archive": str(archive) if archive else None, "file_count": len(files) + 1,
            "core_base_commit": base_commit, "source_worktree_modified": dirty}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New portable Skill directory")
    parser.add_argument("--archive", type=Path, help="Optional new ZIP file outside that directory")
    args = parser.parse_args()
    try:
        result = package(args.output, args.archive)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
