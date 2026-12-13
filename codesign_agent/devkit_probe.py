"""JLCEDA Pro 4.1.126 top-side probe / IPC contact audit for both reviewed boards.

A component pin, a footprint primitive and a machine record are *not* the
same unit. Match physical locations, then count records for each primitive.
"""

import json
import re
from hashlib import sha256
from zipfile import ZipFile

from .production import fields, need

COMPONENTS = ["COMPONENT_NO", "COMPONENT_NAME", "LAYER", "X_COORDINATE", "Y_COORDINATE", "ANGLE"]
PINS = [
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
]


def _unique(items):
    result = {}
    for key, value in items:
        need(key not in result, "Duplicate flying probe field: " + key)
        result[key] = value
    return result


def _read(gerber):
    name = "FlyingProbeTesting.json"
    with ZipFile(gerber) as archive:
        need(
            archive.namelist().count(name) == 1 and archive.getinfo(name).file_size < 50000,
            "Missing or unexpected probe file",
        )
        raw = archive.read(name)
    data = json.loads(raw, object_pairs_hook=_unique)
    fields(data, ["lengthUnit", "remark", "components", "pins"], "probe file")
    need(data["lengthUnit"] == "mil" and data["remark"] == [], "Unreviewed probe unit or remarks")
    for group, cols in (("components", COMPONENTS), ("pins", PINS)):
        section = data[group]
        fields(section, ["fields", "rows"], "probe " + group)
        need(
            section["fields"] == cols and isinstance(section["rows"], list),
            "Unexpected flying probe format",
        )
        for idx, row in enumerate(section["rows"], 1):
            need(
                isinstance(row, list)
                and len(row) == len(cols)
                and type(row[0]) is int
                and row[0] == idx
                and not any(isinstance(v, bool) for v in row),
                "Unexpected probe record",
            )
    return data, sha256(raw).hexdigest()


def _index(native):
    poses, pads, aliases, sites = {}, {}, {}, {}
    for c in native["components"]:
        ref = c["designator"]
        need(ref not in poses, "Duplicate footprint: " + ref)
        poses[ref] = [c[k] for k in ("x", "y", "rotation")]
        for p in c["pads"]:
            key = ref + "." + p["number"]
            site = key, round(p["x"] * 10), round(p["y"] * 10)
            need(site not in sites and p["id"] not in pads, "Ambiguous IPC-D-356A pad: " + key)
            sites[site] = p["id"]
            hole = p["hole"]
            through = p["layer"] == 12
            drill = 0 if hole is None else hole["width"]
            need(
                (hole is None or hole == {"holeType": "ROUND", "width": drill, "height": drill})
                and ((through and drill > 0) or (p["layer"] == 1 and drill == 0)),
                "Unsupported drill: " + key,
            )
            if not p["net"]:
                need(key not in aliases, "Repeated unconnected logical pin: " + key)
                aliases[key] = f"NET_{len(aliases) + 1}"
            pads[p["id"]] = (p, key, through, drill)
    need(
        not set(aliases.values()) & {p["net"] for p, *_ in pads.values()},
        "Floating pin alias collides with net",
    )
    return poses, pads, aliases, sites


def _flying(data, poses, pads, aliases, sites):
    for _, ref, layer, *pose in data["components"]["rows"]:
        need(
            ref in poses and layer == "T" and pose == poses.pop(ref), "Flying probe placement: " + str(ref)
        )
    need(not poses, "Missing probe placements")
    records = {uid: [] for uid in pads}
    for number, label, x, y, *details in data["pins"]["rows"]:
        key = label.replace("_", ".")
        uid = sites.get((key, round(x * 10), round(y * 10)))
        need(uid, "Unexpected probe contact: " + key)
        p, _, through, drill = pads[uid]
        shape = {"RECT": "R", "ELLIPSE": "C", "OVAL": "O"}[p["shape"]]
        net = p["net"] or aliases[key]
        need(
            abs(p["x"] - x) < 1e-5
            and abs(p["y"] - y) < 1e-5
            and label == key.replace(".", "_")
            and details
            == [
                "T",
                "DIP" if through else "SMD",
                net,
                "GND" if net == "GND" else "",
                shape,
                p["width"],
                p["height"],
                drill,
                drill,
                p["rotation"],
            ],
            "Flying probe mismatch: " + key,
        )
        records[uid].append(number)
    for uid, (_, key, through, _) in pads.items():
        need(len(records[uid]) == (2 if through else 1), "Wrong probe contact multiplicity: " + key)
    return records


def _geometry(text, shape, w, h, angle, mask):
    # Observed 4.1.126 CUST 0 dialect: circular records omit Y/rotation;
    # SO8 oblong Y is the distance between its two end-cap centers.
    # A 53.15 mil rectangle is written as Y0531 here. Do not prescribe
    # a rounding direction at exactly half an IPC least significant unit.
    if shape == "ELLIPSE":
        return (
            w == h
            and bool(re.fullmatch(rf"X[0-9]{{4}}Y         S{mask}", text))
            and abs(int(text[1:5]) - 10 * w) <= 0.500001
        )
    if shape == "OVAL":
        need(h > w, "Unreviewed oblong IPC orientation")
        h -= w
    return (
        re.fullmatch(rf"X[0-9]{{4}}Y[0-9]{{4}}R[0-9]{{3}} S{mask}", text)
        and abs(int(text[1:5]) - 10 * w) <= 0.500001
        and abs(int(text[6:10]) - 10 * h) <= 0.500001
        and int(text[11:14]) == angle
    )


def _ipc(lines, native, pads, sites):
    for prefix, value in (("UNITS", "CUST 0"), ("VER", "IPC-D-356A"), ("CODE", "UTF-8")):
        need(
            [s.split() for s in lines if s.split()[:2] == ["P", prefix]] == [["P", prefix, *value.split()]],
            "Unsupported IPC-D-356A header",
        )
    need(lines[-1:] == ["999"], "Unsupported IPC-D-356A termination")
    vias = {
        (v["netName"], round(10 * v["centerX"]), round(10 * v["centerY"])): (uid, v)
        for uid, v in native["vias"]
    }
    need(len(vias) == len(native["vias"]), "Ambiguous IPC via")
    matched = {}
    for lineno, line in enumerate(lines[:-1], 1):
        if line.startswith(("C  ", "P  ", "378", "078", "389")):
            continue
        need(
            len(line) == 74
            and line[:3] in ("317", "327")
            and line[26] == "-"
            and re.fullmatch(r"X[ -][0-9]{6}Y[ -][0-9]{6}", line[41:57]),
            f"Unsupported IPC-D-356A record: {lineno}",
        )
        net, ref, number = line[3:20].strip(), line[20:26].strip(), line[27:32].strip()
        x, y = int(line[42:49]), int(line[50:57])
        if ref == "VIA":
            need(not number and (net, x, y) in vias, "Wrong via in IPC-D-356A")
            uid, v = vias.pop((net, x, y))
            dia = v["viaDiameter"]
            need(
                line[:3] == "317"
                and line[32:41] == f"D{round(v['holeDiameter'] * 10):04}PA00"
                and _geometry(line[57:], "ELLIPSE", dia, dia, 0, 3),
                "IPC-D-356A via geometry",
            )
        else:
            key = ref + "." + number
            uid = sites.pop((key, x, y), None)
            need(uid, "IPC-D-356A pad missing, duplicate or displaced: " + key)
            p, _, through, drill = pads[uid]
            feature = ("317", f"D{round(drill * 10):04}PA00") if through else ("327", "     PA01")
            need(
                net == (p["net"] or "N/C")
                and (line[:3], line[32:41]) == feature
                and _geometry(
                    line[57:], p["shape"], p["width"], p["height"], p["rotation"], 0 if through else 2
                ),
                "IPC-D-356A pad geometry or net mismatch: " + key,
            )
        need(uid not in matched, "Duplicate physical ID")
        matched[uid] = lineno
    need(not sites and not vias, "Missing IPC-D-356A contact")
    return matched


def audit(native, gerber, ipc=None):
    """Keep the original devkit summary API and return line-level links separately."""
    data, digest = _read(gerber)
    poses, pads, aliases, sites = _index(native)
    records = _flying(data, poses, pads, aliases, sites)
    summary = {
        "probe_records": len(data["pins"]["rows"]),
        "unique_pads": len(pads),
        "isolated_alias": aliases,
    }
    matched = {}
    if ipc is not None:
        need(ipc.stat().st_size <= 2_000_000, "Oversized IPC file")
        matched = _ipc(ipc.read_text(encoding="utf-8-sig").splitlines(), native, pads, sites)
        summary.update(
            ipc_pads=len(pads),
            ipc_vias=len(native["vias"]),
            ipc_scope="Contact net, location, access and drills; no trace or aperture interpretation.",
            physical_probe="not_run",
        )
    return summary, {"probe_sha256": digest, "probe_rows": records, "ipc_lines": matched}


def check_points(native, gerber, ipc=None):
    return audit(native, gerber, ipc)[0]
