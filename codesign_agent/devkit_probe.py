"""Cross-check pad/test-point inventory, not a physical flying-probe test."""

import json
import re
from collections import Counter
from zipfile import ZipFile

from .production import need


def check_points(native, gerber, ipc=None):
    poses = {p["designator"]: [p[k] for k in ("x", "y", "rotation")] for p in native["components"]}
    pads = {p["designator"] + "." + q["number"]: q for p in native["components"] for q in p["pads"]}
    with ZipFile(gerber) as archive:
        need(
            archive.namelist().count("FlyingProbeTesting.json") == 1
            and archive.getinfo("FlyingProbeTesting.json").file_size < 50000,
            "Missing or unexpected probe file",
        )
        data = json.loads(archive.read("FlyingProbeTesting.json"))
    need(
        data["lengthUnit"] == "mil"
        and data["components"]["fields"]
        == ["COMPONENT_NO", "COMPONENT_NAME", "LAYER", "X_COORDINATE", "Y_COORDINATE", "ANGLE"]
        and data["pins"]["fields"]
        == [
            "PIN_NO",
            "PIN_NAME",
            "PIN_X",
            "PIN_Y",
            "LAYER",
            "PIN_TYPE",
            "NET_NAME",
            "NET_TYPE",
            "PAD_SHAPE",
            "PAD_SIZEX",
            "PAD_SIZEY",
            "HOLE_SIZE",
            "HOLE_LEN",
            "PAD_ANGLE",
        ],
        "Unexpected flying probe format",
    )
    for idx, ref, layer, *pose in data["components"]["rows"]:
        need(ref in poses and layer == "T" and pose == poses.pop(ref), "Flying probe placement: " + ref)
    need(not poses, "Missing probe placements")
    counts = Counter()
    for idx, row in enumerate(data["pins"]["rows"], 1):
        number, label, x, y, side, mount, net, kind, shape, w, h, d, length, rotation = row
        key = label.replace("_", ".")
        need(number == idx and key in pads, "Unexpected probe contact")
        p = pads[key]
        through = key.startswith("J1.")
        drill = 43.308 if through else 0
        need(
            side == "T"
            and mount == ("DIP" if through else "SMD")
            and net == ("NET_1" if key == "U1.3" else p["net"])
            and kind == ("GND" if net == "GND" else "")
            and abs(p["x"] - x) < 1e-5
            and abs(p["y"] - y) < 1e-5
            and rotation == p["rotation"]
            and [shape, w, h, d, length]
            == [{"RECT": "R", "ELLIPSE": "C", "OVAL": "O"}[p["shape"]], p["width"], p["height"], drill, drill],
            "Flying probe mismatch: " + key,
        )
        counts[key] += 1
    # In 4.1.126 there are two equal records per header pad, one per SMD.
    need(counts == {k: 2 if k.startswith("J1.") else 1 for k in pads}, "Wrong probe contact multiplicity")
    result = {
        "probe_records": sum(counts.values()),
        "unique_pads": len(counts),
        "isolated_alias": {"U1.3": "NET_1"},
    }
    if ipc is None:
        return result
    lines = ipc.read_text(encoding="utf-8-sig").splitlines()
    need(
        "P  UNITS  CUST 0" in lines and "P  VER   IPC-D-356A" in lines and lines[-1:] == ["999"],
        "Unsupported IPC-D-356A units or termination",
    )
    vias = Counter(
        (v["netName"], round(v["centerX"] * 10), round(v["centerY"] * 10)) for _, v in native["vias"]
    )
    for line in lines[:-1]:
        if line.startswith(("C  ", "P  ", "378", "078", "389")):
            continue
        need(
            len(line) == 74
            and line[:3] in ("317", "327")
            and line[26] == "-"
            and re.fullmatch(r"X [0-9]{6}Y [0-9]{6}", line[41:57]),
            "Unsupported IPC-D-356A record",
        )
        net, ref, number = line[3:20].strip(), line[20:26].strip(), line[27:32].strip()
        x, y = int(line[42:49]), int(line[50:57])
        if ref == "VIA":
            need(
                not number
                and line[:3] == "317"
                and line[32:41] == "D0120PA00"
                and line.endswith("S3")
                and vias[net, x, y] == 1,
                "Wrong via in IPC-D-356A",
            )
            del vias[net, x, y]
            continue
        key = ref + "." + number
        need(key in pads, "Unknown/duplicate IPC-D-356A pad: " + key)
        p = pads.pop(key)
        need(
            net == (p["net"] or "N/C")
            and abs(p["x"] * 10 - x) <= 0.50001
            and abs(p["y"] * 10 - y) <= 0.50001
            and (line[:3], line[32:41], line[-2:])
            == (("317", "D0433PA00", "S0") if ref == "J1" else ("327", "     PA01", "S2")),
            "IPC-D-356A pad position, type or net mismatch: " + key,
        )
    need(not pads and not vias, "Missing IPC-D-356A contact")
    return {
        **result,
        "ipc_pads": len(counts),
        "ipc_vias": len(native["vias"]),
        "ipc_scope": "Contact net, location, access and drills; no trace or aperture interpretation.",
        "physical_probe": "not_run",
    }
