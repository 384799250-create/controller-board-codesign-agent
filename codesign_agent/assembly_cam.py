"""Audit actual production artwork against pad-by-pad native geometry in millimetres."""

from itertools import combinations
from math import sqrt
from pathlib import Path
from zipfile import ZipFile

from shapely import normalize
from shapely.geometry import Point
from shapely.ops import unary_union

from .artwork import copper, drills, mask_geometry
from .assembly_native import artwork, one_at
from .assembly_parts import mm
from .production import need

# The export rounds both aperture parameters and coordinates to a 10 nm grid.
# This is a geometric readback bound, never a fabrication tolerance.
BOUND = sqrt(2) * 1e-5 + 1e-10
NOISE_AREA = 1e-4
LAYERS = {".GTL", ".GBL", ".GTS", ".GBS", ".GTP", ".GTO", ".GBO", ".GKO", ".DRL"}


def load(files):
    with ZipFile(files["fabrication"]) as z, ZipFile(files["gerber"]) as full:
        src = {Path(n).suffix: n for n in z.namelist()}
        need(
            len(z.namelist()) == len(LAYERS)
            and set(src) == LAYERS
            and len(full.namelist()) == len(set(full.namelist()))
            and all(
                z.getinfo(n).file_size < 2_000_000
                and full.getinfo(n).file_size < 2_000_000
                and z.read(n) == full.read(n)
                for n in src.values()
            ),
            "Fabrication layers differ from JLCEDA export",
        )
        return {ext: z.read(n).decode() for ext, n in src.items()}


def compare(expected, actual, context):
    need(
        actual.is_valid and actual.geom_type == "Polygon" and not actual.interiors,
        "Unsupported opening: " + context,
    )
    distance = actual.hausdorff_distance(expected)
    diff = actual.symmetric_difference(expected).area
    need(
        distance <= BOUND and diff <= BOUND * expected.length,
        "Contour differs from native footprint: " + context,
    )
    return {"contour_delta_mm": round(distance, 9), "symmetric_difference_mm2": round(diff, 9)}


def path_data(shape, precision=0.0002):
    """Rounded, simplified polygons for inspection only. Never used to take measurements."""
    if shape.is_empty:
        return ""

    def polygons(geom):
        if geom.geom_type == "Polygon":
            yield geom
        elif hasattr(geom, "geoms"):
            for part in geom.geoms:
                yield from polygons(part)

    return "".join(
        "M" + " ".join(f"{round(x, 5)},{round(y, 5)}" for x, y in list(ring.coords)[:-1]) + "Z"
        for poly in polygons(normalize(shape.simplify(precision)))
        for ring in [poly.exterior, *poly.interiors]
    )


def openings(raw, native_path, native, locations):
    top = copper(raw[".GTL"])
    silk = copper(raw[".GTO"])
    mask, flashes = mask_geometry(raw[".GTS"])
    bottom, back = mask_geometry(raw[".GBS"])
    paste = copper(raw[".GTP"], separate=True)
    drills_mm = drills(raw[".DRL"], plated=True)
    holes = unary_union([Point(x, y).buffer(d / 2, quad_segs=32) for x, y, d in drills_mm])
    stencil = unary_union(paste)
    need(
        not mask.intersects(silk) and not stencil.intersects(holes), "Silk on exposed mask or paste on hole"
    )
    need(
        all(
            s.geom_type == "MultiPolygon" and len(s.geoms) == len(rows)
            for s, rows in ((stencil, paste), (mask, flashes), (bottom, back))
        ),
        "Missing, merged or repeated apertures",
    )
    openings = dict(enumerate(flashes, 1))
    backs = dict(enumerate(back, 1))
    shapes = dict(enumerate(paste, 1))
    pads = []
    epad = []
    for c, p, nominal, opening, expected, source in artwork(native_path, native):
        site = locations[p["id"]]
        point = Point(*mm(p))
        label = site["label"]
        i, actual = one_at(openings, point, "top mask: " + label)
        report = {
            "label": label,
            "ref": c["designator"],
            "number": p["number"],
            "uid": p["id"],
            "net": p["net"],
            "xy_mm": mm(p),
            "ipc_line": site["ipc"],
            "probe_rows": site["probe"],
            "shape": p["shape"],
            "nominal_mm2": round(nominal.area, 9),
            "silk_gap_mm": round(actual.distance(silk), 8),
            "mask": {
                "flash": i,
                "area_mm2": round(actual.area, 9),
                **compare(opening, actual, "GTS " + label),
            },
            "nominal_path": path_data(nominal),
            "mask_path": path_data(actual),
            "paste": None,
            "flags": [],
        }
        local = top.intersection(nominal.envelope.buffer(0.5))
        need(
            nominal.difference(local).area <= BOUND * nominal.length
            and local.buffer(BOUND).covers(nominal),
            "Top copper missing under pad: " + label,
        )
        if p["layer"] == 12:
            idx, b = one_at(backs, point, "back mask: " + label)
            report["back_mask"] = {"flash": idx, **compare(opening, b, "GBS " + label)}
            need(
                holes.covers(point) and not stencil.intersects(actual),
                "Wrong through-hole paste or drill: " + label,
            )
        else:
            need(expected is not None, "Missing native stencil: " + label)
            idx, a = one_at(shapes, point, "top paste: " + label)
            result = compare(expected, a, "GTP " + label)
            over = {
                "pad": a.difference(nominal),
                "mask": a.difference(actual),
                "copper": a.difference(local),
            }
            report["flags"] = [name for name, s in over.items() if s.area > NOISE_AREA]
            report["paste"] = {
                **result,
                "source": source,
                "object": idx,
                "area_mm2": round(a.area, 9),
                "outside_mm2": {name: round(s.area, 9) for name, s in over.items()},
                "coverage_pct": round(a.intersection(nominal).area / nominal.area * 100, 5),
                "centroid_offset_mm": [round(a.centroid.x - point.x, 8), round(a.centroid.y - point.y, 8)],
                "path": path_data(a),
                "native_path": path_data(expected),
                "outside_paths": {k: path_data(over[k]) for k in report["flags"]},
            }
        if site["pin"] == "U1.41":
            epad.append(nominal)
        pads.append(report)
    need(not shapes and not openings and not backs, "Unassigned mask or paste aperture")
    thermal = None
    if epad:
        cluster = unary_union(epad)
        thermal_holes = [
            Point(x, y).buffer(d / 2, quad_segs=32)
            for x, y, d in drills_mm
            if cluster.envelope.buffer(0.71).covers(Point(x, y))
        ]
        need(
            len(epad) == 9 and len(thermal_holes) == 16,
            "Unexpected thermal pad segmentation or drill count",
        )
        thermal = {
            "segments": len(epad),
            "holes": len(thermal_holes),
            "top_mask_exposed": sum(h.intersects(mask) for h in thermal_holes),
            "bottom_mask_exposed": sum(h.intersects(bottom) for h in thermal_holes),
            "paste_on_holes": sum(h.intersects(stencil) for h in thermal_holes),
            "envelope_coverage_pct": round(
                cluster.intersection(stencil).area / cluster.envelope.area * 100, 5
            ),
        }
    by_gap = min(pads, key=lambda p: p["silk_gap_mm"])
    stats = {
        "pads": len(pads),
        "top_mask": len(flashes),
        "bottom_mask": len(back),
        "top_paste": len(paste),
        "custom_paste": sum(bool(p["paste"] and p["paste"]["source"] != "PAD") for p in pads),
        "max_paste_error_mm": max(p["paste"]["contour_delta_mm"] for p in pads if p["paste"]),
        "max_mask_error_mm": max(p["mask"]["contour_delta_mm"] for p in pads),
        "min_mask_web_mm": round(min(a.distance(b) for a, b in combinations(flashes, 2)), 8),
        "closest_silk_pad": by_gap["label"],
        "min_silk_gap_mm": by_gap["silk_gap_mm"],
        "overhangs": {k: [p["label"] for p in pads if k in p["flags"]] for k in ("pad", "mask", "copper")},
        "thermal": thermal,
    }
    view = {"top": path_data(top, 0.002), "silk": path_data(silk, 0.002), "holes_mm": drills_mm}
    return stats, pads, view
