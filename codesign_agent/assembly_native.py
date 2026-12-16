"""Nominal top-side pad, mask and stencil geometry from saved JLCEDA footprints."""

from math import isfinite

from shapely.affinity import rotate, translate
from shapely.geometry import Point, Polygon

from .assembly_parts import MIL, mm
from .devkit_cam import pad_art
from .pcb_test import native_records
from .production import need

LAYERS = {5: "TOP_SOLDER_MASK", 6: "BOT_SOLDER_MASK", 7: "TOP_PASTE_MASK", 8: "BOT_PASTE_MASK"}


def polygon(value):
    paths = value["path"]
    need(
        value["fillStyle"] == "SOLID"
        and not value["isBridgingCopper"]
        and not value["refs"]
        and not value["networkList"]
        and len(paths) == 1,
        "Unsupported paste fill",
    )
    path = paths[0]
    need(
        len(path) >= 9 and len(path) % 2 == 1 and path[2] == "L" and path[:2] == path[-2:],
        "Expected a closed straight-sided paste polygon",
    )
    xy = path[:2] + path[3:]
    need(
        all(type(k) in (float, int) and isfinite(k) and abs(k) <= 5000 for k in xy),
        "Invalid paste coordinates",
    )
    poly = Polygon([(x * MIL, y * MIL) for x, y in zip(xy[::2], xy[1::2])])
    need(poly.is_valid and poly.area > 0, "Invalid native paste outline")
    return poly


def definitions(path):
    pads, fills, layers = {}, {}, {}
    for doc, head, v in native_records(path):
        kind, uid, t = doc["docType"], doc["uuid"], head["type"]
        if kind not in ("FOOTPRINT", "PCB") or v is None:
            continue
        need(doc["editVersion"] == "4.1.126", "Unsupported footprint version")
        if t == "COMPONENT":
            need(
                v["footprintPrimitives"] is True and v["pinSwap"] is False, "Unreviewed footprint override"
            )
        if t == "PAD":
            key = (uid, head["id"])
            need(
                kind == "FOOTPRINT"
                and key not in pads
                and v["padType"] == "NORMAL"
                and v["plated"] is True
                and v["defaultPad"].get("radius", 0) == 0
                and not v["specialPad"]
                and v["padLen"] == 0
                and v["bottomSolderExpansion"] == v["topSolderExpansion"]
                and v["bottomPasteExpansion"] == v["topPasteExpansion"]
                and v["padAngle"] % 90 == 0
                and max(abs(v["padOffsetX"]), abs(v["padOffsetY"])) <= 0.015,
                "Unreviewed pad geometry or offset",
            )
            pads[key] = v
        if v.get("layerId") not in LAYERS:
            continue
        layer = v["layerId"]
        if t == "LAYER":
            need(
                kind == "PCB" and layer not in layers and v["use"] is True,
                "Missing or duplicate mask layer",
            )
            layers[layer] = v["layerType"]
            continue
        need(
            t == "FILL" and kind == "FOOTPRINT" and layer == 7,
            "Unsupported mask or stencil primitive: " + t,
        )
        shapes = fills.setdefault(uid, {})
        need(head["id"] not in shapes, "Duplicate paste primitive")
        shapes[head["id"]] = polygon(v)
    need(layers == LAYERS, "Saved board mask or paste layer mismatch")
    return pads, fills


def one_at(shapes, point, name):
    matches = [key for key, shape in shapes.items() if shape.contains(point)]
    need(len(matches) == 1, "Expected one " + name + " at physical pad")
    key = matches[0]
    return key, shapes.pop(key)


def artwork(path, native):
    pads, fills = definitions(path)
    for c in native["components"]:
        fp = c["footprint"]
        shapes = {
            k: translate(rotate(poly, c["rotation"], origin=(0, 0)), *mm(c))
            for k, poly in fills.get(fp, {}).items()
        }
        for p in c["pads"]:
            raw = pads[fp, p["id"][len(c["id"]) :]]
            point = Point(*mm(p))
            swell = raw["topSolderExpansion"]
            # In these two exports a null expansion uses 2 mil of top mask and zero paste swell.
            swell = 2 if swell is None else swell
            need(abs(swell - 1.969) < 1e-8 or swell == 2, "Unsupported mask expansion")
            nominal = rotate(pad_art(p), p["rotation"], origin=point)
            opening = rotate(pad_art(p, swell * MIL), p["rotation"], origin=point)
            expansion = raw["topPasteExpansion"]
            source = None
            stencil = None
            if expansion in (0, None):
                if p["layer"] == 1:
                    stencil = nominal
                    source = "PAD"
            else:
                need(p["layer"] == 1 and abs(expansion + 3937.008) < 1e-8, "Unexpected paste expansion")
                key, stencil = one_at(shapes, point, "independent footprint fill")
                source = "FILL:" + key
            yield c, p, nominal, opening, stencil, source
        need(not shapes, "Unassigned native paste fill: " + c["designator"])
