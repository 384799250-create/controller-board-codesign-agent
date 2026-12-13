"""Build a version-bound inspection plan, never a measurement or an approval."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .devkit_probe import audit
from .logic_image import verify_merged
from .native_revision import reviewed_controller_plan
from .pcb_test import decode_native
from .production import dump, need, read_json, sha

SCHEMA = "jlc-probe-plan/1"
ACCESS = {
    "header": "排针候选点，先核方向、净空与线束占用",
    "smd": "贴片焊点，需确认装配后可达和相邻短接风险",
    "covered": "模组底部接地焊盘，装配后不可从正面直接探测",
    "floating": "悬空脚，独立核对隔离，不接线、不作参考地",
    "via": "过孔定位，未确认阻焊开窗，不作默认测点",
}
# The reviewed behavior comes from the approved example specifications.
# A changed behavior needs a new procedure even if all pins are unchanged.
BEHAVIOR = {
    "logic_outputs": (
        "At app initialization drive all four outputs low. Parse UART SET n 0/1, ALL 0, GET, PING. Replies show channels 1..4. Valid SET/ALL/PING renew a 5000ms lease; GET does not.",
        "Malformed, binary or overlong commands preserve outputs and lease; at 5000ms expiry turn all outputs off. External 10k pulldowns bias pins during reset. Do not claim measured startup waveforms or power external loads.",
        "Fresh EDA checks for four 10k pulldowns; contract/driver pin and memory consistency; real ESP-IDF compile; host logic tests for startup state, all channels, invalid input and timeout boundary. Physical measurements not run.",
    ),
    "temperature": (
        "Ignore first temperature read; sample signed 11-bit temperature every second over I2C.",
        "Report errors, never reuse stale temperature; re-prime on recovery.",
        "Check address conflict, config, first read, negative values, hot recovery, PCB and binary identity.",
    ),
}


def wiring(basis, design):
    """Resolve each signal through its own terminal, never from a GPIO sequence."""
    nets = basis["nets"]
    mapping = {}
    if "i2c" in basis:
        bus = basis["i2c"]
        for pin, row in basis["harness"].items():
            net = row["net"]
            need("J1." + pin in nets[net], "Cable differs from PCB")
            mapping[net] = {"header": "J1." + pin, "peer": "DevKit " + row["devkit"]}
            if "gpio" in row:
                need(row["gpio"] == bus[net.lower()], "Bus pin mismatch")
                mapping[net]["gpio"] = row["gpio"]
        pads = basis["parts"]["U1"]["pads"]
        addr = 0x48 | sum((pads[str(7 - n)] == "VDD33") << n for n in range(3))
        need(addr == bus["address"], "Address strap mismatch")
        return mapping, [bus["sda"], bus["scl"], addr, bus["frequency_hz"]]
    plan = reviewed_controller_plan(design)
    outputs = []
    for r in sorted(plan["assignments"], key=lambda a: int(a["header_pin"])):
        header, peer = "J2." + r["header_pin"], "U1." + r["module_pin"]
        net = r["net"]
        need({header, peer} <= set(nets[net]), "Output differs from PCB")
        mapping[net] = {"header": header, "peer": peer, "gpio": r["gpio"]}
        outputs.append(r["gpio"])
    for r in plan["uart"]["signals"]:
        net = r["net"]
        pin = "U1." + r["module_pin"]
        need(set(nets[net]) == {r["peer"], pin}, "UART differs from PCB")
        mapping[net] = {"header": r["peer"], "peer": pin, "gpio": r["gpio"], "direction": r["direction"]}
    return mapping, outputs


def firmware(design, table, image, elf):
    required = design["workflow"]["generate_firmware"]
    need((image is None) == (elf is None), "Supply both merged BIN and ELF")
    if image is None:
        need(not required, "Current plan requires the matching merged BIN and ELF")
        return None
    facts = {r["id"]: r["value"] for r in design["facts"] if r["status"] == "confirmed"}
    kit = "expansion" in design
    (fn,) = design["functions"]
    need(
        fn["id"] == ("temperature" if kit else "logic_outputs")
        and tuple(facts[fn[k + "_fact"]] for k in ("behavior", "failure", "acceptance"))
        == BEHAVIOR[fn["id"]]
        and (kit or facts["timeout_ms"] == 5000),
        "Unreviewed firmware behavior; revise bench procedures",
    )
    need(image.stat().st_size <= 0x310000 and elf.stat().st_size <= 12_000_000, "Oversized firmware input")
    raw = image.read_bytes()
    result = verify_merged(elf.read_bytes(), raw, table, expansion=kit)
    return dict(result, merged_sha256=sha256(raw).hexdigest())


def geometry(native, summary, links):
    points = []
    for part in native["components"]:
        ref = part["designator"]
        counts = Counter(p["number"] for p in part["pads"])
        sequence = Counter()
        for p in part["pads"]:
            num = p["number"]
            pin = ref + "." + num
            sequence[num] += 1
            label = pin if counts[num] == 1 else f"{pin}#{sequence[num]}"
            access = (
                "floating"
                if not p["net"]
                else "header"
                if p["layer"] == 12
                else "covered"
                if pin == "U1.41"
                else "smd"
            )
            points.append(
                {
                    "label": label,
                    "pin": pin,
                    "ref": ref,
                    "access": access,
                    "uid": p["id"],
                    "net": p["net"],
                    "alias": summary["isolated_alias"].get(pin),
                    "x": round(p["x"], 6),
                    "y": round(p["y"], 6),
                    "shape": p["shape"],
                    "width": p["width"],
                    "height": p["height"],
                    "angle": p["rotation"],
                    "drill": p["hole"]["width"] if p["hole"] else 0,
                    "probe": links["probe_rows"][p["id"]],
                    "ipc": links["ipc_lines"][p["id"]],
                }
            )
    for idx, (uid, v) in enumerate(native["vias"], 1):
        label = f"V{idx:02}"
        points.append(
            {
                "label": label,
                "pin": None,
                "ref": None,
                "access": "via",
                "uid": uid,
                "net": v["netName"],
                "alias": None,
                "x": v["centerX"],
                "y": v["centerY"],
                "shape": "ELLIPSE",
                "width": v["viaDiameter"],
                "height": v["viaDiameter"],
                "angle": 0,
                "drill": v["holeDiameter"],
                "probe": [],
                "ipc": links["ipc_lines"][uid],
            }
        )
    route = [
        {k: v[k] for k in ("netName", "layerId", "width", "startX", "startY", "endX", "endY")}
        for _, v in native["lines"]
    ]
    x, y, _, _, top, right, *_ = native["outlines"][0]["path"]
    need(
        len({p["label"] for p in points}) == len(points)
        and all(x <= p["x"] <= right and y <= p["y"] <= top for p in points),
        "Ambiguous or out-of-board site",
    )
    return {"bounds": [x, y, right, top], "unit": "mil", "points": points, "tracks": route}


def build(manifest, design, ipc, image=None, elf=None):
    """Recalculate PCB/CAM before generating a plan."""
    return derive(manifest, design, ipc, image, elf, recorded=None)


def derive(manifest, design, ipc, image, elf, *, recorded):
    from .bench_steps import steps
    from .circuit_basis import derive_basis

    manifest, design, ipc = map(Path, (manifest, design, ipc))
    spec = read_json(design)
    inventory = read_json(manifest)
    paths = {f["role"]: manifest.parent / f["path"] for f in inventory["files"]}
    ipc_hash = sha(ipc)
    native = decode_native(paths["pcb_native"])
    summary, links = audit(native, paths["gerber"], ipc)
    with TemporaryDirectory(prefix="pcb-points-") as tmp:
        basis = derive_basis(
            manifest, design, destination=Path(tmp) / "pcb" if recorded is None else None, recorded=recorded
        )
    mapping, table = wiring(basis, spec)
    fw = firmware(spec, table, image, elf)
    board = geometry(native, summary, links)
    rows = steps(basis, mapping, fw)
    points = {p["label"] for p in board["points"]}
    need(all(set(row["points"]) <= points for row in rows), "Unknown point in procedure")
    need(
        sha(ipc) == ipc_hash
        and sha(design) == basis["design_sha256"]
        and sha(manifest) == basis["manifest_sha256"]
        and all(sha(p) == basis["source_files_sha256"][k] for k, p in paths.items())
        and (not fw or (sha(elf) == fw["elf_sha256"] and sha(image) == fw["merged_sha256"])),
        "Inputs changed during probe audit",
    )
    report = {
        "schema": SCHEMA,
        "project": spec["project"]["id"],
        "basis": basis,
        "firmware": fw,
        "contact_audit": dict(summary, probe_sha256=links["probe_sha256"], ipc_sha256=ipc_hash),
        "wiring": mapping,
        "geometry": board,
        "access": ACCESS,
        "steps": rows,
        "status": "plan_prepared",
        "physical": "not_run",
        "approvals": "none",
    }
    return dict(report, plan_sha256=sha256(dump(report)).hexdigest())
