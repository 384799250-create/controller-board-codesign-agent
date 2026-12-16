"""Compare *both* reviewed CAMs, including plated paths at the same physical contacts."""

from pathlib import Path
from zipfile import ZipFile

from shapely.affinity import translate
from shapely.geometry import Point, box
from shapely.prepared import prep

from .artwork import copper, drills
from .assembly_cam import path_data
from .pcb_test import native_records
from .production import need, read_json

EXTS = {".GTL", ".GBL", ".GTO", ".GBO", ".DRL"}


def geometry(candidate, base, frame):
    inputs = {r["name"]: base / r["path"] for r in candidate["files"] if r["role"] == "fabrication"}
    if frame["panel"]:
        raw = {
            Path(k).suffix: v.read_text(encoding="utf-8")
            for k, v in inputs.items()
            if k != "Drill_NPTH_Carrier.DRL" and Path(k).suffix in EXTS
        }
    else:
        with ZipFile(inputs["fabrication.zip"]) as z:
            seen = [v for v in z.infolist() if Path(v.filename).suffix in EXTS]
            need(
                len(seen) == len(EXTS) and all(v.file_size <= 2_000_000 for v in seen),
                "Unexpected baseline artwork",
            )
            raw = {Path(v.filename).suffix: z.read(v).decode() for v in seen}
    need(set(raw) == EXTS, "Incomplete baseline artwork")
    holes = drills(raw.pop(".DRL"), plated=True)
    return {k: copper(v) for k, v in raw.items()}, holes


def groups(layers, holes, sites, shift):
    shapes = [
        (key, prep(g)) for key in (".GTL", ".GBL") for g in getattr(layers[key], "geoms", [layers[key]])
    ]
    roots = list(range(len(shapes)))

    def at(k, point):
        indexes = [i for i, (l, g) in enumerate(shapes) if l == k and g.covers(point)]
        need(len(indexes) == 1, "Absent or ambiguous CAM contact: " + str(point))
        return indexes[0]

    for x, y, _ in holes:
        pt = Point(x, y)
        top, bottom = roots[at(".GTL", pt)], roots[at(".GBL", pt)]
        if top != bottom:
            roots = [top if i == bottom else i for i in roots]
    dx, dy = shift
    return {key: roots[at(".GTL", Point(x + dx, y + dy))] for key, (x, y) in sites.items()}


def validate_labels(native_path, native):
    strings = {}
    for d, h, v in native_records(native_path):
        if d["docType"] == "PCB" and h["type"] == "STRING" and v and v["layerId"] == 3:
            need(
                v["angle"] == 0
                and v["mirror"] is False
                and v["reverse"] is False
                and v["origin"] == "CENTER_MIDDLE",
                "Unreviewed silkscreen text transform",
            )
            point = (v["x"], v["y"])
            need(point not in strings, "Repeated board marking")
            strings[point] = (v["text"], h["id"])
    lookup = {
        "VDD33": "3V3",
        "UART_TX": "TX",
        "UART_RX": "RX",
        **{f"OUT_{i}": f"OUT{i}" for i in range(1, 5)},
    }
    labels = {}
    for c in native["components"]:
        for pad in c["pads"]:
            if pad["layer"] != 12:
                continue
            key = c["designator"] + "." + pad["number"]
            text = lookup.get(pad["net"], pad["net"])
            matches = [
                xy for xy in strings if abs(xy[0] - pad["x"]) < 1e-5 and 80 <= pad["y"] - xy[1] <= 110
            ]
            need(
                len(matches) == 1 and strings[matches[0]][0] == text,
                "Wrong native connector legend: " + key,
            )
            labels[key] = {"text": text, "uid": strings.pop(matches[0])[1]}
    return labels, [v[0] for v in strings.values()]


def connections(roots, panel):
    tests = (
        [("J2." + str(i), ["U1." + str(j) for j in range(4, 8)]) for i in range(1, 5)]
        if panel
        else [("U1." + str(i), ["J1.1", "J1.4"]) for i in (7, 6, 5)]
    )
    output = {}
    for key, choices in tests:
        matches = [name for name in choices if roots[name] == roots[key]]
        need(len(matches) == 1, "Ambiguous route at " + key)
        output[key] = matches[0]
    return output


def check_networks(before, after, pads, panel):
    """Match connected partitions, including exposed pad segments and isolated NC pins."""
    now = {p["label"]: p["net"] or p["label"] for p in pads}
    expected = dict(now)
    if panel:
        # The previous J2 order was GPIO 4/5/6/7. Only the module endpoints moved.
        expected.update({f"U1.{i + 3}": now[f"J2.{i}"] for i in range(1, 5)})
    else:
        expected["U1.7"] = now["J1.4"]  # LM75B A0 was low on the earlier board.
    for caption, actual, nets in (("Current", after, now), ("Baseline", before, expected)):
        need(
            len(nets) == len(pads)
            and actual.keys() == nets.keys()
            and all((actual[a] == actual[b]) == (nets[a] == nets[b]) for a in nets for b in nets),
            caption + " CAM nets differ from the expected revision or an unused pad is connected",
        )


def compare(review_path, native_path, native, frame, pads, checked):
    review = read_json(review_path)
    old = review["baseline"]["candidate"]
    now = review["candidate"]
    panel = frame["panel"]
    need(
        not checked["change_comparison"]["semantic_bom_cpl_changed"]
        and old["coordinate_frame"] == now["coordinate_frame"],
        "A common assembly frame is required",
    )
    labels, markings = validate_labels(native_path, native)
    src, prior_holes = geometry(old, review_path.parent, frame)
    dst, new_holes = geometry(now, review_path.parent, frame)
    need(sorted(prior_holes) == sorted(new_holes), "Changed hole map")
    shift = frame["translation_mm"]
    sites = {p["label"]: p["xy_mm"] for p in pads}
    before = groups(src, prior_holes, sites, shift)
    after = groups(dst, new_holes, sites, shift)
    check_networks(before, after, pads, panel)
    first, last = connections(before, panel), connections(after, panel)
    changed = [{"pin": p, "before": v, "now": last[p]} for p, v in first.items() if last[p] != v]
    need(changed, "Expected an electrically distinct baseline")
    dx, dy = shift
    boundary = translate(box(*frame["bounds_mm"]), dx, dy)
    delta = {}
    for key in (".GTL", ".GBL"):
        plus = dst[key].difference(src[key]).intersection(boundary)
        minus = src[key].difference(dst[key]).intersection(boundary)
        delta[key] = {
            "added_mm2": round(plus.area, 9),
            "removed_mm2": round(minus.area, 9),
            "added": path_data(translate(plus, -dx, -dy)),
            "removed": path_data(translate(minus, -dx, -dy)),
        }
    silk = sum(src[k].symmetric_difference(dst[k]).area for k in (".GTO", ".GBO"))
    return {
        "baseline": old["revision"],
        "silk_delta_mm2": round(silk, 9),
        "indistinguishable_silk": silk < 1e-7,
        "changed": changed,
        "copper": delta,
        "labels": labels,
        "markings": markings,
    }
