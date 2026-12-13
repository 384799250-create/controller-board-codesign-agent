"""Rebuild the chip and driver probes from C and run only local tests."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CASE = Path(__file__).resolve().parent
ROOT = CASE.parents[2]
sys.path.insert(0, str(ROOT))
from codesign_agent.devkit_firmware import header, profile, verify_hardware
from codesign_agent.production import need, read_json, sha, write_json

MODEL = CASE / "model"
ARC = ROOT / "artifacts/behavior/2026-12-13-devkit-temperature"
API = CASE.parent / "mixed-controller/simulation/wokwi-api.h"


def run(out, sdk, gcc):
    sdk = sdk.resolve(strict=True)
    gcc = gcc.resolve(strict=True)
    clang = sdk / "bin" / ("clang.exe" if os.name == "nt" else "clang")
    need(
        sha(API) == "a4031b0f9c6b8b9b57c0a43a6fc661be88794fc40b4ed8f4e6835f1a29564a29", "Wrong Chips API header"
    )
    out = out.resolve()
    need(
        not any(out.is_relative_to(p) for p in (MODEL, ARC, sdk, CASE / "firmware")),
        "Choose another output directory",
    )
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ)
    env["PATH"] = str(gcc.parent) + os.pathsep + env.get("PATH", "")
    records = {
        "sdk": (sdk / "VERSION").read_text(encoding="utf-8").splitlines(),
        "header_sha256": sha(API),
        "steps": [],
        "scope": "Node Chips API stand-in and host driver. No Wokwi, MCU, hardware or user observation.",
    }

    def call(label, command):
        args = [str(item) for item in command]
        result = subprocess.run(args, cwd=out, env=env, capture_output=True)
        for log, stream in (("stdout", result.stdout), ("stderr", result.stderr)):
            if stream:
                (out / (label + "." + log + ".txt")).write_bytes(stream)
        short = []
        for arg in args:
            for path, key in ((out, "<out>"), (sdk, "<sdk>"), (gcc, "<gcc>"), (ROOT, "<repo>")):
                arg = arg.replace(str(path), key)
            short.append(arg.replace(os.sep, "/"))
        records["steps"].append(dict(name=label, command=short, exit_code=result.returncode))
        write_json(out / "report.json", records)
        need(result.returncode == 0, label + " failed; see local logs")
        return result.stdout.decode("utf-8")

    src = CASE / "firmware/src"
    tests = CASE / "firmware/tests/test_lm75b.c"
    flags = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror"]
    host = out / ("test-driver.exe" if os.name == "nt" else "test-driver")
    call("gcc-version", [gcc, "-dumpfullversion"])
    call("node-version", ["node", "--version"])
    call("host-build", [gcc, *flags, "-I", src, src / "lm75b.c", tests, "-o", host])
    need("PASS 65536" in call("host-run", [host]), "Driver did not finish")
    base = [
        clang,
        "--target=wasm32-wasi",
        "--sysroot=" + str(sdk / "share/wasi-sysroot"),
        "-nostartfiles",
        "-Wl,--no-entry",
    ]
    chip = "lm75b.chip.wasm"
    call(
        "compile-chip",
        [
            *base,
            "-Wl,--import-memory",
            "-Wl,--export-table",
            "-I",
            API.parent,
            *flags,
            "-Wno-unused-function",
            MODEL / "lm75b.chip.c",
            "-o",
            out / chip,
        ],
    )
    artifacts = [chip]
    for stage, rev in (("initial", "48"), ("revision", "49")):
        hw = ARC / stage
        spec = read_json(hw / "input.json")
        _, sheet, board = verify_hardware(spec, hw)
        blob = header(profile(spec, sheet, board)).encode()
        inc = out / rev
        inc.mkdir()
        (inc / "board_config.h").write_bytes(blob)
        target = "driver-" + rev + ".wasm"
        call(
            "compile-" + rev,
            [
                *base,
                *flags,
                "-I",
                inc,
                "-I",
                src,
                src / "lm75b.c",
                MODEL / "driver-probe.c",
                "-o",
                out / target,
            ],
        )
        artifacts.append(target)
    for name in ("test-model.cjs", "test-pair.cjs", "lm75b.chip.json"):
        shutil.copyfile(MODEL / name, out / name)
    records["outputs"] = {n: sha(out / n) for n in artifacts}
    records["inputs"] = {
        f.relative_to(CASE).as_posix(): sha(f)
        for f in [
            src / "lm75b.c",
            src / "lm75b.h",
            tests,
            *(
                MODEL / n
                for n in (
                    "lm75b.chip.c",
                    "driver-probe.c",
                    "lm75b.chip.json",
                    "test-model.cjs",
                    "test-pair.cjs",
                )
            ),
        ]
    }
    for name in ("model", "pair"):
        test = json.loads(call("test-" + name, ["node", out / ("test-" + name + ".cjs")]))
        need(test["status"] == "passed", "Local model check failed")
        write_json(out / (name + ".json"), test)
    records["matches_reviewed_bytes"] = all(sha(MODEL / n) == sha(out / n) for n in artifacts)
    write_json(out / "report.json", records)
    need(records["matches_reviewed_bytes"], "WASM artifacts differ; check compiler and sources before using")
    return records["outputs"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("output", "wasi-sdk", "gcc"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.wasi_sdk, args.gcc), indent=2))
