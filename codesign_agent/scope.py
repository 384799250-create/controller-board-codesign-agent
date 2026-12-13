"""Bind simultaneous voltage captures to an existing native-board inspection plan."""

import math
import re
from datetime import datetime
from hashlib import sha256

from .production import dump, fields, need, string
from .scope_csv import parse
from .scope_metrics import screen

SCHEMA = "pcb-scope-v1"
LOCATION = {
    "K03": ("J1.4", {"VDD33": ("J1.1", "C1.1", "U1.8")}),
    "K04": ("J1.4", {"VDD33": ("J1.1",), "SDA": ("J1.2", "U1.1"), "SCL": ("J1.3", "U1.2")}),
    "P03": ("J1.2", {"VDD33": ("J1.1", "C1.1", "C2.1", "U1.2", "J3.1")}),
    "P04": ("J1.2", {"VDD33": ("J1.1",), "EN": ("J1.3", "C3.1", "U1.3")}),
}
MODES = {"K03": ("rail",), "K04": ("bus",), "P03": ("rail",), "P04": ("start", "restart", "reset")}
INSTRUMENT = ("serial", "instrument", "probe", "calibration", "captured_at", "operator", "running_image")
SOURCE_KEYS = {"fixture": (), "scope": INSTRUMENT, "simulation": ("case", "study_sha256", "trace_sha256")}
ACQUISITION = (
    "source",
    "mode",
    "step",
    "ground",
    "channels",
    "conditions",
    "stable_s",
    "stable_basis",
    "origin",
)
TITLE = {
    "rail": "工作供电",
    "bus": "总线时序",
    "start": "冷上电",
    "restart": "断电恢复",
    "reset": "外部复位",
}


def identity(plan):
    b = plan["basis"]
    return {
        "project": plan["project"],
        "plan_sha256": plan["plan_sha256"],
        "pcb_uuid": b["pcb_uuid"],
        "pcb_sha256": b["source_files_sha256"]["pcb_native"],
        "design_sha256": b["design_sha256"],
        "merged_sha256": plan["firmware"]["merged_sha256"] if plan["firmware"] else None,
    }


def text_field(s, field):
    string(s, field)
    need(len(s) <= 600 and s.strip() == s and s.isprintable(), "Use plain text for " + field)


def sites(plan, step, ground, links, trace):
    need(step in {s["id"] for s in plan["steps"]} and step in LOCATION, "Unsupported step for this board")
    reference, expected = LOCATION[step]
    labels = {p["label"]: p for p in plan["geometry"]["points"]}
    need(ground == reference, "Ground does not match the selected PCB and procedure")
    fields(links, trace.channels, "CSV channel mapping")

    def point(net, pin):
        row = labels.get(pin)
        need(
            row and row["net"] == net and row["pin"] == pin, "Pin does not match the native PCB net: " + net
        )
        return {k: row[k] for k in ("label", "net", "uid", "ipc", "probe")}

    mapping = {}
    for channel, binding in links.items():
        fields(binding, ["net", "pin"], "scope channel")
        net, pin = binding["net"], binding["pin"]
        if channel.upper() in {"VDD33", "EN", "SDA", "SCL"}:
            need(net == channel.upper(), "Named trace and signal disagree")
        need(
            net not in mapping and net in expected and pin in expected[net],
            "Wrong or repeated probe point: " + channel,
        )
        mapping[net] = dict(channel=channel, **point(net, pin))
    need(set(mapping) == set(expected), "Capture all required nets simultaneously")
    return {"reference": point("GND", ground), "signals": mapping}


def source_checks(plan, meta, files):
    fields(meta, ACQUISITION, "capture settings")
    source, mode, step = meta["source"], meta["mode"], meta["step"]
    need(
        source in SOURCE_KEYS and step in MODES and mode in MODES[step], "Invalid source or procedure mode"
    )
    text_field(meta["conditions"], "conditions")
    if mode in ("start", "restart"):
        text_field(meta["stable_basis"], "stability definition")
        t = meta["stable_s"]
        need(type(t) in (float, int) and math.isfinite(t), "Specify the observed stable time in seconds")
    else:
        need(meta["stable_s"] is None and meta["stable_basis"] is None, "Unexpected stability parameters")
    origin = meta["origin"]
    fields(origin, SOURCE_KEYS[source], "source provenance")
    for k, v in origin.items():
        text_field(v, k)
    expected = {"trace.csv"}
    if source == "scope":
        expected.add("wiring.txt")
        date = datetime.fromisoformat(origin["captured_at"])
        need("T" in origin["captured_at"] and date.tzinfo is not None, "Use ISO capture time with offset")
        image = origin["running_image"]
        need(
            image in ("not_running", "unknown") or re.fullmatch("[a-f0-9]{64}", image),
            "Use the actual running image hash, unknown or not_running",
        )
        need(
            image in ("unknown", "not_running") or image == identity(plan)["merged_sha256"],
            "Running firmware differs from the plan",
        )
        evidence = files.get("wiring.txt", b"")
        need(
            0 < len(evidence) <= 128000 and evidence != files.get("trace.csv"),
            "Missing separate wiring evidence",
        )
        record = evidence.decode("utf-8-sig")

        # A text transcript is retained as a declaration, not authenticated.
        # Keep each channel on its own line so swaps and prefix collisions
        # (J1.1 vs J1.10, CH1 vs CH10) cannot slip through a substring check.
        def token(s):
            return r"(?<![A-Za-z0-9_.-])" + re.escape(s) + r"(?![A-Za-z0-9_.-])"

        need(
            "\x00" not in record
            and re.search(token(origin["serial"]), record)
            and re.search(token(meta["ground"]), record),
            "Wiring notes must identify the specimen and ground",
        )
        for channel, p in meta["channels"].items():
            lines = [line for line in record.splitlines() if re.search(token(channel), line)]
            need(
                len(lines) == 1
                and re.search(token(p["pin"]), lines[0])
                and not any(
                    re.search(token(other["pin"]), lines[0])
                    for ch, other in meta["channels"].items()
                    if ch != channel
                ),
                "List each channel with its actual pad on a separate line: " + channel,
            )
    if source == "simulation":
        expected.update({"curve.dat.gz", "study.json"})
    need(set(files) == expected, "Unexpected or missing captured input")


def analyze(plan, meta, files):
    source_checks(plan, meta, files)
    if meta["source"] == "simulation":
        from .scope_replay import verify_source

        verify_source(plan, meta, files)
    trace = parse(files["trace.csv"])
    if meta["source"] == "scope":
        need(
            not any(ch.upper().startswith("SIM") for ch in trace.channels),
            "Simulation channels cannot be submitted as instrument data",
        )
    pins = sites(plan, meta["step"], meta["ground"], meta["channels"], trace)
    nets = {net: trace.channels[row["channel"]] for net, row in pins["signals"].items()}
    result = screen(meta["mode"], trace, nets, plan["basis"]["rail_v"], meta["stable_s"])
    observed = meta["source"] == "scope"
    fw = identity(plan)["merged_sha256"]
    if observed and fw and meta["origin"]["running_image"] != fw:
        result["issues"].append("IMAGE_UNCONFIRMED")
        if not result["flags"]:
            result["screening"] = "insufficient"
    # Exact canonical samples also identify a copy with only units/header,
    # column order or whitespace changed (where floats normalize identically).
    samples = sha256(dump([trace.time, nets])).hexdigest()
    data = dict(
        schema=SCHEMA,
        board=identity(plan),
        acquisition=meta,
        sites=pins,
        **result,
        observation="instrument_declaration_unverified" if observed else "reference_only",
        physical_acceptance="pending",
        approvals="none",
        samples_sha256=samples,
        files_sha256={k: sha256(raw).hexdigest() for k, raw in sorted(files.items())},
    )
    return dict(data, capture_sha256=sha256(dump(data)).hexdigest())
