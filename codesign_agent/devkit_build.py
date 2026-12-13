"""Compile only the reviewed ESP-IDF project for the verified expansion. Never upload."""

import os
import shutil
import subprocess
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .devkit_firmware import COMPILED, INPUTS, SDK, SOURCE, prepare, verify_build
from .logic_image import merge
from .production import need, read_json, sha, write_json


@contextmanager
def short_path(root, letter):
    """Use a short Windows path for ESP-IDF/CMake. Never release an unrelated mapping."""
    if os.name != "nt" or len(str(root)) < 30:
        yield root
        return
    drive = letter + ":"
    alias = Path(drive + "/")
    need(not alias.exists(), "Build requires an unused short drive: " + drive)
    subprocess.run(["subst", drive, str(root)], check=True)
    try:
        need(alias.samefile(root), "Build drive points to another directory")
        yield alias
    finally:
        need(alias.samefile(root), "Temporary drive changed; not removing " + drive)
        subprocess.run(["subst", drive, "/D"], check=True)


def installed(core):
    packages = core / "packages"
    version = read_json(core / "platforms/espressif32/platform.json")["version"]
    need(version == "6.10.0", "Install platform espressif32 6.10.0 in the supplied core directory")
    versions = {
        name: read_json(packages / name / "package.json")["version"]
        for name in ("framework-espidf", "toolchain-xtensa-esp-elf", "tool-esptoolpy")
    }
    need(
        versions
        == {
            "framework-espidf": "3.50400.0",
            "toolchain-xtensa-esp-elf": "14.2.0+20241119",
            "tool-esptoolpy": "1.40501.0",
        },
        "Unexpected ESP-IDF toolchain",
    )
    checked = {n: sha(packages / "framework-espidf" / n) for n in SDK}
    need(checked == SDK, "Unreviewed ESP-IDF I2C or UART definition")
    return dict(platform_version=version, package_versions=versions, sdk_source_hashes=checked)


def build(spec, hardware, interpreter, core, output):
    import time

    core = Path(core).resolve(strict=True)
    python = Path(interpreter).resolve(strict=True)
    hardware = Path(hardware).resolve(strict=True)
    out = Path(output).resolve()
    need(
        not out.exists() and not any(out.is_relative_to(p) for p in (core, hardware, SOURCE)),
        "New build directory outside the sources required",
    )
    report = installed(core)
    source = out / "firmware"
    values = prepare(spec, hardware, source)
    inputs = {n: sha(source / n) for n in (*INPUTS, "src/board_config.h")}
    proof = out / "build-proof"
    proof.mkdir()
    write_json(proof / "build-source-hashes.json", inputs)
    report.update(
        command=[
            "<platformio-python>",
            "-m",
            "platformio",
            "run",
            "--project-dir",
            "<working-copy>",
            "-e",
            "n16r8",
        ],
        build_exit_code=None,
        build_source_bytes_unchanged=False,
    )
    start = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="kit-") as tmp, ExitStack() as stack:
            stage = Path(tmp).resolve()
            cache = stack.enter_context(short_path(core, "V"))
            work = stack.enter_context(short_path(stage, "W"))
            copy = work / "firmware"
            shutil.copytree(source, copy)
            need(
                {p.relative_to(copy).as_posix(): sha(p) for p in copy.rglob("*") if p.is_file()} == inputs,
                "Unexpected file in build copy",
            )
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.upper().startswith(("PLATFORMIO_", "IDF_", "PYTHONPATH", "PYTHONHOME"))
            }
            env.update(
                PLATFORMIO_CORE_DIR=cache.as_posix(),
                PLATFORMIO_BUILD_DIR=(copy / ".pio/kit-build").as_posix(),
                PLATFORMIO_SETTING_ENABLE_TELEMETRY="No",
            )
            command = [str(python), "-m", "platformio", "run", "--project-dir", copy.as_posix(), "-e", "n16r8"]
            with (out / "target-build.txt").open("xb") as log:
                result = subprocess.run(command, cwd=copy, env=env, stdout=log, stderr=subprocess.STDOUT)
            report["build_exit_code"] = result.returncode
            need(result.returncode == 0, "Target build failed; see target-build.txt")
            need(
                installed(core)
                == {k: report[k] for k in ("platform_version", "package_versions", "sdk_source_hashes")},
                "Toolchain changed during build",
            )
            need(
                all(sha(copy / n) == sha(source / n) == digest for n, digest in inputs.items()),
                "Build changed its sources",
            )
            report["build_source_bytes_unchanged"] = True
            root = copy / ".pio/kit-build/n16r8"
            compiled = proof / "compiled"
            compiled.mkdir()
            for n in COMPILED:
                item = {
                    "sdkconfig.h": root / "config/sdkconfig.h",
                    "sdkconfig.resolved.txt": copy / "sdkconfig.n16r8",
                }.get(n, root / n)
                shutil.copyfile(item, compiled / n)
            report.update(
                output_files_sha256={n: sha(compiled / n) for n in COMPILED},
                output_files_bytes={n: (compiled / n).stat().st_size for n in COMPILED},
            )
    finally:
        report["elapsed_seconds"] = round(time.monotonic() - start, 3)
        write_json(proof / "build-environment.json", report)
    image, record = merge(compiled, values, expansion=True)
    (proof / "firmware-merged.bin").write_bytes(image)
    write_json(proof / "merge-map.json", record)
    return dict(
        status="target_build_verified",
        **verify_build(values, source, proof),
        physical="not_run",
        user="pending",
    )
