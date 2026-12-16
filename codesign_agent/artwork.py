"""JLCEDA 4.1.126 positive-polarity artwork subset. Reject other dialects."""

import math
import re

from shapely.geometry import GeometryCollection, LineString, MultiPoint, Point, box
from shapely.ops import polygonize, unary_union

from .production import need


def obround(x, y, width, height):
    need(min(width, height) > 0, "Invalid obround aperture")
    dx, dy = max(0, width - height) / 2, max(0, height - width) / 2
    axis = LineString([(x - dx, y - dy), (x + dx, y + dy)]) if dx or dy else Point(x, y)
    return axis.buffer(min(width, height) / 2, quad_segs=32)


def _envelope(text):
    rows = [s.strip() for s in text.splitlines() if s.strip()]
    ops = [s for s in rows if not s.startswith("G04")]
    need(
        ops[:2] == ["%FSLAX45Y45*%", "%MOMM*%"]
        and rows[-1] == "M02*"
        and rows.count("M02*") == 1
        and rows.count("%FSLAX45Y45*%") == 1
        and rows.count("%MOMM*%") == 1
        and all(not s.startswith("G04") or s.count("*") == 1 and s.endswith("*") for s in rows),
        "Unexpected Gerber header, comment or termination",
    )


def copper(text, *, separate=False):
    _envelope(text)
    need("%FSLAX45Y45*%" in text and "%MOMM*%" in text, "Unsupported Gerber units/coordinate format")
    aps = {}
    pieces = []
    cur = None
    ap = None
    region = False
    rings = []
    ring = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("G04") or s in ["G75*", "M02*", "%FSLAX45Y45*%", "%MOMM*%"]:
            continue
        m = re.fullmatch(r"%ADD(\d+)([CRO]),([0-9.]+)(?:X([0-9.]+))?\*%", s)
        if m:
            need(
                not region
                and int(m[1]) >= 10
                and int(m[1]) not in aps
                and (m[2] == "C") == (m[4] is None)
                and 0 < float(m[3]) <= 100
                and 0 < float(m[4] or m[3]) <= 100,
                "Invalid/duplicate aperture",
            )
            aps[int(m[1])] = (m[2], float(m[3]), float(m[4] or m[3]))
            continue
        m = re.fullmatch(r"(?:G54)?D(\d+)\*", s)
        if m:
            need(not region and int(m[1]) in aps, "Unknown Gerber aperture")
            ap = aps[int(m[1])]
            continue
        if s == "G36*":
            need(not region, "Nested Gerber region")
            region = True
            rings = []
            ring = []
            continue
        if s == "G37*":
            if ring:
                rings.append(ring)
            need(region and rings and all(len(r) >= 3 for r in rings), "Malformed Gerber region")
            shape = GeometryCollection()
            for points in rings:
                # Gerber contours may touch themselves after 0.00001mm coordinate
                # rounding. Node the exact edges and apply even-odd fill to each face;
                # never buffer/repair the copper to create a connection.
                need(points[-1] == points[0], "Open Gerber contour")
                faces = list(polygonize(unary_union(LineString(points))))
                selected = []
                for face in faces:
                    q = face.representative_point()
                    crossings = 0
                    for (x1, y1), (x2, y2) in zip(points, points[1:]):
                        if (y1 > q.y) != (y2 > q.y) and q.x < (x2 - x1) * (q.y - y1) / (y2 - y1) + x1:
                            crossings += 1
                    if crossings % 2:
                        selected.append(face)
                need(selected, "Empty Gerber contour")
                shape = shape.symmetric_difference(unary_union(selected))
            pieces.append(shape)
            region = False
            continue
        m = re.fullmatch(r"(G0[123])?X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*", s)
        need(m is not None, "Unsupported Gerber operation: " + s)
        mode, x, y, i, j, d = m.groups()
        end = (int(x) / 1e5, int(y) / 1e5)
        d = int(d)
        need((mode in ("G02", "G03")) == (i is not None) and (d == 1 or i is None), "Unexpected arc parameters")
        if d == 2:
            if region:
                if ring:
                    rings.append(ring)
                ring = [end]
        elif d == 3:
            need(not region and ap is not None, "Bad flash")
            if ap[0] == "O":
                pieces.append(obround(*end, ap[1], ap[2]))
                cur = end
                continue
            shape = (
                Point(end).buffer(ap[1] / 2, quad_segs=32)
                if ap[0] == "C"
                else box(end[0] - ap[1] / 2, end[1] - ap[2] / 2, end[0] + ap[1] / 2, end[1] + ap[2] / 2)
            )
            pieces.append(shape)
        else:
            need(cur is not None, "Missing start")
            points = [cur, end]
            if mode in ["G02", "G03"]:
                need(i is not None and j is not None, "Missing arc center")
                cx, cy = cur[0] + int(i) / 1e5, cur[1] + int(j) / 1e5
                r = math.hypot(cur[0] - cx, cur[1] - cy)
                need(
                    0 < r <= 1000 and abs(math.hypot(end[0] - cx, end[1] - cy) - r) < 0.0001,
                    "Gerber arc radii disagree",
                )
                a = math.atan2(cur[1] - cy, cur[0] - cx)
                b = math.atan2(end[1] - cy, end[0] - cx)
                sweep = (b - a) % (2 * math.pi) if mode == "G03" else -((a - b) % (2 * math.pi))
                sweep = sweep or (2 * math.pi if mode == "G03" else -2 * math.pi)
                n = max(8, math.ceil(abs(sweep) * r / 0.005))
                points = [
                    (cx + r * math.cos(a + sweep * k / n), cy + r * math.sin(a + sweep * k / n))
                    for k in range(n + 1)
                ]
                points[0] = cur
                points[-1] = end
            if region:
                need(ring, "Gerber contour must begin with a move")
                ring.extend(points[1:])
            else:
                need(ap is not None and ap[0] == "C", "Unsupported track aperture")
                pieces.append(LineString(points).buffer(ap[1] / 2, quad_segs=32))
        cur = end
    need(not region, "Unclosed region")
    return pieces if separate else unary_union(pieces)


def drills(text, *, plated=None):
    """Only explicit decimal metric, absolute hit lists from JLCEDA and the reviewed panel."""
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    kinds = [s for s in lines if s.startswith(";TYPE=")]
    need(
        kinds in ([";TYPE=PLATED"], [";TYPE=NON_PLATED"])
        and (plated is None or plated == (kinds == [";TYPE=PLATED"])),
        "Unknown or wrong drill plating",
    )
    instructions = [s for s in lines if not s.startswith(";")]
    need(
        instructions[:2] == ["M48", "METRIC,LZ,0000.00000"]
        and instructions[-1:] == ["M30"]
        and instructions.count("%") == 1,
        "Unsupported drill header or termination",
    )
    sep = instructions.index("%")
    need(sep > 2 and instructions[sep : sep + 3] == ["%", "G05", "G90"], "Absolute drill mode required")
    tools = {}
    for line in instructions[2:sep]:
        m = re.fullmatch(r"T(\d+)C(\d+\.\d+)", line)
        need(m and int(m[1]) not in tools and 0 < float(m[2]) < 100, "Invalid drill tool: " + line)
        tools[int(m[1])] = float(m[2])
    tool, holes, positions = None, [], set()
    for line in instructions[sep + 3 : -1]:
        m = re.fullmatch(r"T(\d+)", line)
        if m:
            tool = int(m[1])
            need(tool in tools, "Undefined drill tool")
            continue
        m = re.fullmatch(r"X(-?\d+(?:\.\d+)?)Y(-?\d+(?:\.\d+)?)", line)
        need(m and tool in tools, "Unsupported drill operation: " + line)
        point = float(m[1]), float(m[2])
        need(point not in positions, "Repeated drill hit")
        positions.add(point)
        holes.append((*point, tools[tool]))
    need(holes, "Empty drill job")
    return holes


def mask_geometry(text):
    """Read only this export's flash-only mask and its exact RoundRect macro."""
    _envelope(text)
    expected = "%AMRoundRect*1,1,$1,$2,$3*1,1,$1,$4,$5*1,1,$1,0-$2,0-$3*1,1,$1,0-$4,0-$5*20,1,$1,$2,$3,$4,$5,0*20,1,$1,$4,$5,0-$2,0-$3,0*20,1,$1,0-$2,0-$3,0-$4,0-$5,0*20,1,$1,0-$4,0-$5,$2,$3,0*4,1,4,$2,$3,$4,$5,0-$2,0-$3,0-$4,0-$5,$2,$3,0*%"
    aperture = {}
    macro = False
    current = None
    items = []
    from shapely.affinity import translate

    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("G04") or s in ["G75*", "M02*", "%FSLAX45Y45*%", "%MOMM*%"]:
            continue
        if s.startswith("%AM"):
            need(s == expected, "Unknown aperture macro")
            need(not macro, "Duplicate mask macro")
            macro = True
            continue
        definition = re.match(r"%ADD(\d+)", s)
        if definition:
            code = int(definition[1])
            need(code >= 10 and code not in aperture, "Invalid or duplicate mask aperture")
        m = re.fullmatch(r"%ADD(\d+)RoundRect,([0-9.X-]+)\*%", s)
        if m:
            d, x1, y1, x2, y2 = map(float, m[2].split("X"))
            need(
                macro
                and 0 < d <= 100
                and max(map(abs, (x1, y1, x2, y2))) <= 100
                and x1 * y2 != x2 * y1
                and ((x1 == -x2 and y1 == y2) or (x1 == x2 and y1 == -y2)),
                "Missing macro or unsupported rounded rectangle",
            )
            aperture[int(m[1])] = MultiPoint([(x1, y1), (x2, y2), (-x1, -y1), (-x2, -y2)]).convex_hull.buffer(
                d / 2, quad_segs=32
            )
            continue
        m = re.fullmatch(r"%ADD(\d+)O,([0-9.]+)X([0-9.]+)\*%", s)
        if m:
            need(max(float(m[2]), float(m[3])) <= 100, "Oversized obround mask")
            aperture[int(m[1])] = obround(0, 0, float(m[2]), float(m[3]))
            continue
        m = re.fullmatch(r"%ADD(\d+)C,([0-9.]+)\*%", s)
        if m:
            need(0 < float(m[2]) <= 100, "Invalid mask diameter")
            aperture[int(m[1])] = Point(0, 0).buffer(float(m[2]) / 2, quad_segs=32)
            continue
        m = re.fullmatch(r"G54D(\d+)\*", s)
        if m:
            need(int(m[1]) in aperture, "Unknown mask aperture")
            current = aperture[int(m[1])]
            continue
        m = re.fullmatch(r"G01X(-?\d+)Y(-?\d+)D03\*", s)
        need(m is not None and current is not None, "Unsupported mask operation: " + s)
        items.append(translate(current, int(m[1]) / 1e5, int(m[2]) / 1e5))
    return unary_union(items), items
