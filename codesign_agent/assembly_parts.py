"""Reconcile native JLCEDA 4.1.126 UTF-16 exports with the board and normalized review."""

import csv
import re
from decimal import Decimal

from .production import need, number

BOM = (
    "No.|Quantity|Comment|Designator|Footprint|Value|Manufacturer Part|Manufacturer|Supplier Part|Supplier"
)
CPL = "Designator|Device|Footprint|Mid X|Mid Y|Ref X|Ref Y|Pad X|Pad Y|Pins|Layer|Rotation|SMD|Comment|Value|Type|Supplier|Datasheet"
MIL = 0.0254
ROUNDING = 0.0005


def table(path, columns):
    with path.open(encoding="utf-16", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", strict=True)
        need(reader.fieldnames == columns.split("|"), "Expected JLCEDA native export columns: " + path.name)
        rows = list(reader)
    need(
        rows and all(None not in row and None not in row.values() for row in rows),
        "Incomplete native export",
    )
    return rows


def check_fields(row, props, columns, ref):
    for key in columns:
        src = {"Device": "DeviceName", "Comment": "Name", "Footprint": "FootprintName"}.get(key, key)
        need(row[key] == props.get(src, ""), f"Native {key} mismatch: {ref}")


def grouped_bom(path, parts, normalized, panel):
    seen = set()
    groups = {}
    for i, row in enumerate(table(path, BOM), 1):
        refs = row["Designator"].split(",")
        code = row["Supplier Part"]
        need(
            row["No."] == str(i) and row["Quantity"] == str(len(refs)) and code not in groups,
            "Unexpected native BOM quantity or duplicate group: " + code,
        )
        groups[code] = i
        for ref in refs:
            need(ref in parts and ref not in seen, "Unexpected or repeated native BOM reference: " + ref)
            seen.add(ref)
            p = parts[ref]
            check_fields(
                row,
                p,
                [
                    "Comment",
                    "Footprint",
                    "Value",
                    "Manufacturer Part",
                    "Manufacturer",
                    "Supplier Part",
                    "Supplier",
                ],
                ref,
            )
            need(
                p["Supplier"] == "LCSC" and p["Add into BOM"] == "yes" and p["PCB Layer"] == "TopLayer",
                "Part not included or not on top: " + ref,
            )
            need(
                normalized[ref]
                == {
                    "code": code,
                    "model": p["Manufacturer Part"],
                    "footprint": p["Supplier Footprint" if panel else "FootprintName"],
                },
                "Review BOM differs from JLCEDA: " + ref,
            )
    need(seen == set(parts), "Missing native BOM reference")
    return groups


def point(row, key):
    result = []
    for axis in "XY":
        raw = row[f"{key} {axis}"]
        need(
            re.fullmatch(r"-?\d+(?:\.\d{1,3})?mm", raw),
            "Expected explicit native mm coordinates: " + row["Designator"],
        )
        result.append(Decimal(raw[:-2]))
    return result


def mm(item):
    return [round(item[k] * MIL, 8) for k in ("x", "y")]


def delta(a, b):
    return [round(float(x) - y, 8) for x, y in zip(a, b, strict=True)]


def shifted(point, shift):
    return [round(float(x) + y, 8) for x, y in zip(point, shift, strict=True)]


def reconcile(native, netlist, bom, cpl, review, frame):
    components = {c["designator"]: c for c in native["components"]}
    parts = {c["props"]["Designator"]: c["props"] for c in netlist["components"].values()}
    need(
        len(parts) == len(netlist["components"]) == len(native["components"]) == len(components)
        and set(parts) == set(components) == set(review["bom"]) == set(review["cpl"]),
        "Review/PCB part sets differ",
    )
    groups = grouped_bom(bom, parts, review["bom"], frame["panel"])
    shift = frame["translation_mm"]
    result = {}
    for row in table(cpl, CPL):
        ref = row["Designator"]
        need(ref not in result and ref in parts, "Extra or repeated native placement: " + ref)
        p, c = parts[ref], components[ref]
        check_fields(
            row, p, ["Device", "Footprint", "Value", "Comment", "Type", "Supplier", "Datasheet"], ref
        )
        pins = [pad for pad in c["pads"] if pad["number"] == "1"]
        layers = {pad["layer"] for pad in c["pads"]}
        need(
            len(pins) == 1 and layers in ({1}, {12}) and row["Pins"] == str(len(c["pads"])),
            "Physical pin count/type: " + ref,
        )
        pin = pins[0]
        smd = layers == {1}
        need(
            smd or pin["shape"] == "RECT" and all(q["shape"] == "ELLIPSE" for q in c["pads"] if q != pin),
            "Expected square header pin 1: " + ref,
        )
        angle = c["rotation"]
        need(
            angle in (0, 90, 180, 270)
            and row["Rotation"] == str(angle)
            and row["Layer"] == "T"
            and row["SMD"] == ("Yes" if smd else "No"),
            "Native rotation, layer or assembly group: " + ref,
        )
        mid, origin, first = [point(row, k) for k in ("Mid", "Ref", "Pad")]
        center, pin1 = mm(c), mm(pin)
        dxy, d1 = delta(mid, center), delta(first, pin1)
        need(mid == origin and max(map(abs, dxy)) <= ROUNDING, "Native CPL origin differs: " + ref)
        need(max(map(abs, d1)) <= ROUNDING, "Native CPL physical pin 1 differs: " + ref)
        coord = review["cpl"][ref]
        group = "smd" if smd else "tht"
        # inspect_candidate already removed a single translation using Decimal.
        need(
            [number(coord[k]) for k in ("x", "y")] == mid
            and coord["layer"] == "Top"
            and number(coord["rotation"]) == angle
            and coord["group"] == "cpl_" + group,
            "Normalized placement differs from native position, rotation or group: " + ref,
        )
        result[ref] = {
            "ref": ref,
            "component_uid": c["id"],
            "footprint_uid": c["footprint"],
            "group": group,
            "bom_row": groups[p["Supplier Part"]],
            "lcsc": p["Supplier Part"],
            "mpn": p["Manufacturer Part"],
            "manufacturer": p["Manufacturer"],
            "value": row["Value"],
            "device": p["DeviceName"],
            "footprint": p["FootprintName"],
            "review_footprint": review["bom"][ref]["footprint"],
            "physical_pads": len(c["pads"]),
            "pin_numbers": len({q["number"] for q in c["pads"]}),
            "layer": "Top",
            "rotation": angle,
            "origin_mm": center,
            "mid_mm": list(map(float, mid)),
            "mid_error_mm": dxy,
            "review_mid_mm": shifted(mid, shift),
            "pin1_uid": pin["id"],
            "pin1_net": pin["net"],
            "pin1_mm": pin1,
            "pin1_cpl_mm": list(map(float, first)),
            "pin1_error_mm": d1,
            "review_pin1_mm": shifted(pin1, shift),
        }
    need(set(result) == set(parts), "Missing native placement")
    return dict(sorted(result.items()))
