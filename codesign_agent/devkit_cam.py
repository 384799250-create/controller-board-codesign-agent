"""Measure an actual LM75B expansion export. No factory or physical claims."""

import re
import zipfile

from shapely.geometry import LineString, Point, Polygon, box

from .artwork import copper, drills, mask_geometry, obround
from .devkit import PARTS, PROFILE, connections
from .devkit_probe import check_points
from .production import need, read_json


def contacts(native, readback, netlist):
    from .devkit_board import PLACEMENTS

    catalog = read_json(PROFILE)["parts"]
    refs = {c["props"]["Designator"]: c["props"] for c in netlist["components"].values()}
    pads = {}
    need(set(refs) == PARTS.keys(), "Wrong expansion population")
    for c in native["components"]:
        ref = c["designator"]
        expected = catalog[PARTS[ref][1]]
        props = refs[ref]
        need([c[k] for k in ("x", "y", "rotation")] == PLACEMENTS[ref], "Unreviewed placement: " + ref)
        need(
            props["Manufacturer Part"] == expected["manufacturer_part"]
            and props["Supplier Part"] == expected["lcsc_id"]
            and props.get("Value") == expected["properties"].get("Value"),
            "Wrong expansion component: " + ref,
        )
        for p in c["pads"]:
            key = ref + "." + p["number"]
            pin = next((v for v in expected["pads"] if v["padNumber"] == p["number"]), None)
            sign = 1 if c["rotation"] == 0 else -1
            need(
                pin
                and key not in pads
                and p["shape"] == pin["shape"]
                and p["rotation"] == c["rotation"]
                and p["layer"] == (12 if ref == "J1" else 1)
                and all(abs(p[k] - c[k] - sign * pin[k]) < 0.00001 for k in ("x", "y"))
                and all(p[k] == pin[k] for k in ("width", "height")),
                "Unexpected pad: " + key,
            )
            if ref == "J1":
                need(
                    p["hole"] == {"holeType": "ROUND", "width": 43.308, "height": 43.308},
                    "Header drill mismatch",
                )
            pads[key] = p
    need(
        len(pads) == 18
        and pads["U1.3"]["net"] == ""
        and next(c["locked"] for c in readback["components"] if c["designator"] == "J1") is True,
        "OS must be isolated and J1 locked",
    )
    address = 0x49 if pads["U1.7"]["net"] == "VDD33" else 0x48
    for net, ends in connections(address - 0x48).items():
        need(all(pads[pin]["net"] == net for pin in ends), "Wrong PCB connection: " + net)
    return pads, address


def layers(files):
    with zipfile.ZipFile(files["fabrication"]) as z, zipfile.ZipFile(files["gerber"]) as g:
        names = {
            "Gerber_" + k
            for k in (
                "TopLayer.GTL",
                "BottomLayer.GBL",
                "BoardOutlineLayer.GKO",
                "TopSilkscreenLayer.GTO",
                "BottomSilkscreenLayer.GBO",
                "TopPasteMaskLayer.GTP",
                "TopSolderMaskLayer.GTS",
                "BottomSolderMaskLayer.GBS",
            )
        } | {"Drill_PTH_Through.DRL"}
        extra = {
            "Drill_PTH_Through_Via.DRL",
            "FlyingProbeTesting.json",
            "PCB下单必读.txt",
            "Gerber_DocumentLayer.GDL",
            "Gerber_DrillDrawingLayer.GDD",
        }
        need(
            set(g.namelist()) == names | extra
            and all(x.file_size < 2_000_000 for x in z.infolist() + g.infolist()),
            "Unexpected Gerber archive",
        )
        need(
            len(z.namelist()) == len(names)
            and set(z.namelist()) == names
            and len(g.namelist()) == len(set(g.namelist()))
            and all(z.read(n) == g.read(n) for n in names),
            "CAM layers differ from JLCEDA export",
        )
        need(
            {n for n in g.namelist() if n.endswith(".DRL")}
            == {"Drill_PTH_Through.DRL", "Drill_PTH_Through_Via.DRL"},
            "Unexpected drill job",
        )
        raw = {n: z.read(n).decode() for n in names}
        subset = drills(g.read("Drill_PTH_Through_Via.DRL").decode(), plated=True)
    return raw, subset


def xy(p):
    return p["x"] * 0.0254, p["y"] * 0.0254


def pad_art(pad, expansion=0):
    """Nominal pad or 2 mil solder-mask swell, in millimetres."""
    x, y = xy(pad)
    w, h = pad["width"] * 0.0254, pad["height"] * 0.0254
    if pad["shape"] == "RECT":
        shape = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
        return shape.buffer(expansion, quad_segs=32) if expansion else shape
    return obround(x, y, w + 2 * expansion, h + 2 * expansion)


def stencil(key, pad):
    if not key.startswith("R"):
        return pad_art(pad)
    # This R0603 has a non-rectangular, notched aperture. Match the reviewed
    # export, oriented with the pad. Matching is not approval of the overhang.
    x, y = xy(pad)
    sign = 1 if key in ("R1.2", "R2.1") else -1
    outline = [
        (0.44166, 0.45),
        (0.49165, 0.39997),
        (0.49165, -0.40002),
        (0.44166, -0.45001),
        (-0.35834, -0.45001),
        (-0.40835, -0.40002),
        (-0.40835, -0.15799),
        (-0.03835, -0.15799),
        (-0.03835, 0.17201),
        (-0.40835, 0.17201),
        (-0.40835, 0.39997),
        (-0.35834, 0.45),
    ]
    return Polygon([(x + sign * dx, y + sign * dy) for dx, dy in outline])


def verify(files, native, rb, netlist):
    from .devkit_board import layout_identity
    from .native_revision import document

    pads, address = contacts(native, rb, netlist)
    layout_identity(
        document(files["pcb_native"], "PCB", native["pcb_uuid"]),
        {"pin_nets": {"7": pads["U1.7"]["net"]}, "nets": connections(address - 0x48)},
    )
    raw, subset = layers(files)
    check_points(native, files["gerber"])
    need(copper(raw["Gerber_BottomSilkscreenLayer.GBO"]).is_empty, "Unexpected bottom silk")
    outline_ops = [s for s in raw["Gerber_BoardOutlineLayer.GKO"].splitlines() if s and not s.startswith("G04")]
    # JLCEDA emits one unused, variable D11. Only D10 may be selected below.
    need(
        len(outline_ops) == 12
        and re.fullmatch(r"%ADD11C,\d+\.\d+\*%", outline_ops[3])
        and outline_ops[:3] + outline_ops[4:]
        == [
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%ADD10C,0.1016*%",
            "G75*",
            "G54D10*",
            "G01X0Y0D02*",
            "G01X0Y2159000D01*",
            "G01X2286000Y2159000D01*",
            "G01X2286000Y0D01*",
            "G01X0Y0D01*",
            "M02*",
        ],
        "Extra, missing or unsupported outline operation",
    )
    outline = [
        (int(x) / 1e5, int(y) / 1e5)
        for x, y in re.findall(r"X(-?\d+)Y(-?\d+)D0[12]", raw["Gerber_BoardOutlineLayer.GKO"])
    ]
    need(outline == [(0, 0), (0, 21.59), (22.86, 21.59), (22.86, 0), (0, 0)], "Expansion outline mismatch")
    holes = drills(raw["Drill_PTH_Through.DRL"], plated=True)
    vias = [(*xy(v), v["hole"] * 0.0254) for v in rb["vias"]]
    header = [(*xy(p), p["hole"]["width"] * 0.0254) for key, p in pads.items() if key.startswith("J1.")]
    for exp, actual in ((vias, subset), (vias + header, holes)):
        need(
            len(exp) == len(set(actual)) == len(actual)
            and all(sum(max(abs(a - b) for a, b in zip(u, v)) < 0.0001 for u in actual) == 1 for v in exp),
            "Wrong hole diameter, position or via drill subset",
        )
    need(
        len(vias) == 7 and len(header) == 4 and all(v["net"] == "GND" for v in rb["vias"]),
        "Unexpected via plan",
    )
    top, bottom, silk, paste = (
        copper(raw["Gerber_" + k])
        for k in ("TopLayer.GTL", "BottomLayer.GBL", "TopSilkscreenLayer.GTO", "TopPasteMaskLayer.GTP")
    )
    (mt, ts), (mb, bs) = (
        mask_geometry(raw["Gerber_" + k]) for k in ("TopSolderMaskLayer.GTS", "BottomSolderMaskLayer.GBS")
    )
    need((len(ts), len(bs)) == (18, 4), "Unexpected mask flashes")
    board = box(0, 0, 22.86, 21.59)
    for shape in (top, bottom, silk, paste, mt, mb):
        need(board.covers(shape), "Artwork extends outside board")
    need(silk.disjoint(mt), "Top silk on exposed pad")
    shapes = [(l, g) for l, art in enumerate((top, bottom), 1) for g in getattr(art, "geoms", [art])]
    component = list(range(len(shapes)))

    def label(layer, point):
        indexes = [i for i, (l, g) in enumerate(shapes) if l == layer and g.covers(point)]
        need(len(indexes) == 1, "Absent or ambiguous CAM copper at " + str(point))
        return indexes[0]

    for x, y, d in holes:
        pt = Point(x, y)
        i, j = label(1, pt), label(2, pt)
        need(all(shapes[k][1].covers(pt.buffer(d / 2 + 0.1)) for k in (i, j)), "PTH copper registration")
        component = [component[i] if r == component[j] else r for r in component]
    nets = {}
    for key, p in pads.items():
        name = p["net"] or key
        copper_pad = pad_art(p).buffer(-0.0001)
        need(
            top.covers(copper_pad) and (not key.startswith("J1.") or bottom.covers(copper_pad)),
            "Copper pad dimensions differ: " + key,
        )
        i = component[label(1, Point(xy(p)))]
        need(nets.setdefault(name, i) == i, "Open network: " + name)
    need(len(set(nets.values())) == len(nets) == 5, "CAM short including unused OS")
    need(set(component) == set(nets.values()), "Unassigned CAM copper island")
    for v in rb["vias"]:
        need(component[label(1, Point(xy(v)))] == nets["GND"], "Via off ground")
    for line in rb["lines"]:
        path = LineString([xy(line), (line["ex"] * 0.0254, line["ey"] * 0.0254)])
        i = label(line["layer"], path.interpolate(0.5, normalized=True))
        need(
            component[i] == nets[line["net"]]
            and shapes[i][1].covers(path.buffer(line["width"] * 0.0127 - 0.001)),
            "CAM track position or width differs: " + line["id"],
        )
    overhang = []
    for shape, keys in (
        (mt, list(pads)),
        (mb, [k for k in pads if k.startswith("J1.")]),
        (paste, [k for k in pads if not k.startswith("J1.")]),
    ):
        need(len(shape.geoms) == len(keys), "Wrong aperture count")
        for key in keys:
            point = Point(xy(pads[key]))
            opened = [g for g in shape.geoms if g.covers(point)]
            need(len(opened) == 1 and opened[0].centroid.distance(point) < 0.12, "Shifted aperture: " + key)
            expected = stencil(key, pads[key]) if shape is paste else pad_art(pads[key], 0.0508)
            need(expected.symmetric_difference(opened[0]).area < 0.0002, "Unreviewed aperture shape: " + key)
            if shape is paste and opened[0].difference(mt).area > 1e-6:
                overhang.append(key)
    need(set(overhang) == {"R1.1", "R1.2", "R2.1", "R2.2"}, "Unreviewed stencil overhang")
    return {
        "status": "passed",
        "method": "Gerber plated-hole graph, pad/track/NC and aperture registration",
        "parts": len(rb["components"]),
        "connected_contacts": 17,
        "nets": 4,
        "plated_holes": len(holes),
        "vias": len(vias),
        "header_holes": len(header),
        "outline_mm": [22.86, 21.59],
        "isolated": ["U1.3"],
        "address_7bit": address,
        "copper_outside_outline": False,
        "duplicate_drilling": False,
        "silk_mask_gap_mm": round(silk.distance(mt), 6),
        "paste_apertures": len(paste.geoms),
        "paste_beyond_mask_mm2": round(paste.difference(mt).area, 6),
        "paste_beyond_copper_mm2": round(paste.difference(top).area, 6),
        "review_stencil": sorted(overhang),
        "manufacturing": "blocked",
        "physical_test": "not_run",
    }


def render(path, files, address):
    """Render the exported board, not the simulated carrier."""
    raw, _ = layers(files)
    top = copper(raw["Gerber_TopLayer.GTL"])
    bottom = copper(raw["Gerber_BottomLayer.GBL"])
    solder = mask_geometry(raw["Gerber_TopSolderMaskLayer.GTS"])[0].intersection(top)
    silk = copper(raw["Gerber_TopSilkscreenLayer.GTO"])
    holes = drills(raw["Drill_PTH_Through.DRL"], plated=True)
    colors = [(bottom, "#185853"), (top, "#228274"), (solder, "#e3bf74"), (silk, "#fff9e6")]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="850" viewBox="0 0 22.86 21.59">',
        f"<title>JLCEDA LM75B 0x{address:02X} — top CAM and exposed pads</title>",
        '<rect width="22.86" height="21.59" fill="#103f40"/><g transform="translate(0 21.59) scale(1,-1)">',
    ]
    svg.extend(shape.svg(scale_factor=0, fill_color=color, opacity=1) for shape, color in colors)
    svg.extend(f'<circle cx="{x}" cy="{y}" r="{d / 2}" fill="#101819"/>' for x, y, d in holes)
    path.write_text("".join(svg) + "</g></svg>", encoding="utf-8")
    try:
        from PIL import Image, ImageDraw
    except ModuleNotFoundError as error:
        if error.name != "PIL":
            raise
        return  # Offline CAM always includes SVG; the bitmap preview is optional.
    image = Image.new("RGB", (2700, 2550), "#103f40")
    draw = ImageDraw.Draw(image)

    def coords(ring):
        return [(round(3000 * x / 25.4), round(2550 - 3000 * y / 25.4)) for x, y in ring.coords]

    for shape, color in colors:
        mask = Image.new("L", image.size)
        pen = ImageDraw.Draw(mask)
        for g in sorted(getattr(shape, "geoms", [shape]), key=lambda p: -p.area):
            if g.geom_type != "Polygon":
                continue
            for i, ring in enumerate([g.exterior, *g.interiors]):
                pen.polygon(coords(ring), fill=0 if i else 255)
        image.paste(color, mask=mask)
    for x, y, d in holes:
        cx, cy, r = 3000 * x / 25.4, 2550 - 3000 * y / 25.4, 1500 * d / 25.4
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#101819")
    image.resize((900, 850), Image.Resampling.LANCZOS).save(path.with_suffix(".png"))


def description(report):
    g = report["cam_connectivity"]
    lines = [
        "# 嘉立创 EDA 温度扩展板检查",
        "",
        f"LM75B 7 位地址 0x{g['address_7bit']:02X}；板框 22.86 × 21.59 mm。U1.3 OS 单独隔离。",
        "4 网、17 个有网焊盘、11 个镀通孔（7 过孔、4 排针孔）已独立核对。",
        "",
    ]
    lines += [n + "： " + ", ".join(v) + "  " for n, v in report["native_consistency"]["networks"].items()]
    lines += [
        "",
        f"14 处钢网开口；R1、R2 合计超出阻焊 {g['paste_beyond_mask_mm2']:.6f} mm²，待嘉立创工程审核。",
        "开发板、线束与实际供电余量另验。未做整板物理仿真，用户待反馈，未放行生产，实板未测。",
        "",
    ]
    return "\n".join(lines)
