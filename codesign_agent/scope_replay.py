"""Project the reviewed local circuit's raw traces onto plan nets for algorithm replay."""

import gzip
import json
import zlib
from hashlib import sha256
from io import BytesIO

from . import circuit
from .production import dump, need
from .scope import LOCATION
from .transients import evaluate, studies


def scenario(plan, study, key):
    need(
        study["schema"] == circuit.SCHEMA and dump(study["basis"]) == dump(plan["basis"]),
        "Study does not match the PCB and design",
    )
    need(
        study["study_sha256"]
        == sha256(dump({k: v for k, v in study.items() if k != "study_sha256"})).hexdigest(),
        "Incorrect study digest",
    )
    cases = list(studies(plan["basis"]))
    need([c.key for c in cases] == [row["id"] for row in study["cases"]], "Unknown or missing replay cases")
    case = next((c for c in cases if c.key == key), None)
    need(case, "Unknown replay case")
    row = next(r for r in study["cases"] if r["id"] == key)
    return case, row


def convert(plan, study, key, compressed):
    case, row = scenario(plan, study, key)
    digest = sha256(compressed).hexdigest()
    need(row["files_sha256"]["curve.dat.gz"] == digest, "Wrong archived waveform")
    try:
        with gzip.open(BytesIO(compressed), "rb") as f:
            data = f.read(5_000_000)
    except (zlib.error, EOFError, gzip.BadGzipFile) as exc:
        raise ValueError(f"Corrupt archived waveform: {key}") from exc
    need(len(data) < 5_000_000, "Oversized waveform")
    curve = circuit.parse_curve(case, data)
    # Verify the historical case separately. None of its measured outputs,
    # crossings or gate windows is input to scope_metrics.
    need(
        dump(evaluate(case, curve)) == dump({k: v for k, v in row.items() if k != "files_sha256"}),
        "Wrong simulation result for archived waveform",
    )
    mode = "restart" if case.params.get("off_ms") else case.kind
    step = {
        "bus": "K04",
        "start": "P04",
        "reset": "P04",
        "rail": "K03" if "i2c" in plan["basis"] else "P03",
    }[case.kind]
    ground, pins = LOCATION[step]
    labels = [(n.upper(), idx) for idx, n in enumerate(case.vectors, 1) if n != "src"]
    channels = {"SIM" + n: {"net": n, "pin": pins[n][0]} for n, _ in labels}
    cols = [0, *[idx for _, idx in labels]]
    lines = [",".join(["time_s", *(ch + "_V" for ch in channels)])]
    lines.extend(",".join(repr(sample[i]) for i in cols) for sample in curve)
    stable = basis = None
    if case.kind == "start":
        p = case.params
        stable = (p["off_ms"] + p["fall_ms"]) * 1e-3 + p["ramp_ms"] * 1e-3
        basis = "仿真输入：供电爬升段结束。"
    meta = {
        "source": "simulation",
        "step": step,
        "mode": mode,
        "ground": ground,
        "channels": channels,
        "conditions": case.title,
        "stable_s": stable,
        "stable_basis": basis,
        "origin": {"case": key, "study_sha256": study["study_sha256"], "trace_sha256": digest},
    }
    return meta, ("\n".join(lines) + "\n").encode()


def verify_source(plan, meta, files):
    from .__main__ import _object

    study = json.loads(files["study.json"].decode("utf-8-sig"), object_pairs_hook=_object)
    settings, raw = convert(plan, study, meta["origin"]["case"], files["curve.dat.gz"])
    need(
        dump(settings) == dump(meta) and files["trace.csv"] == raw,
        "Replay settings or CSV differ from the original simulation",
    )
