"""Read-only change gates for incremental edits on the reviewed JLCEDA folder project.

Only the original editor writes EDA files. The functions here compare the original
document and the saved copy independently of the editor's success flags.
"""
from collections import Counter
from copy import deepcopy
import hashlib
import json

from .changes import compare_specs
from .interfaces import verify_uart_export
from .planner import build_plan
from .production import dump, need, read_json, sha


MODEL = "ESP32-S3-WROOM-1-N8R8"
LEGACY_CAPTION = "J2: digital outputs (1..4)"
SCH = "sch/Schematic1/P1.esch2"
PCB = "pcb/PCB2.epcb2"
# Measured top-layer paths between U1 and the first vias, mil, width 10 mil.
# No other layout or routing is implied by these points.
OLD = {"OUT_1": [[655.5, 500.2], [700, 500.2], [800, 400.2], [800, 375.2]],
       "OUT_3": [[655.5, 400.2], [700, 400.2], [835, 265.2], [835, 0.2]]}
NEW = {"OUT_1": [[655.5, 400.2], [775, 400.2], [800, 375.2]],
       "OUT_3": [[655.5, 500.2], [730, 500.2], [835, 395.2], [835, 0.2]]}


def reviewed_controller_plan(spec):
    """Project an already validated design onto the reviewed four-channel hardware."""
    hw = deepcopy(spec)
    # Project the *checked* co-design spec to the hardware-only planner.
    # Neither the source spec nor its firmware decisions are overwritten.
    if hw["project"]["mode"] == "codesign":
        hw["project"]["mode"] = "hardware_only"
        hw["workflow"]["generate_firmware"] = False
        hw["firmware"] = None
    plan = build_plan(hw)
    need(plan["uart"]["model"] == MODEL and plan["uart"]["baud"] == 115200
         and "output_header" in spec["workflow"]["locked_components"]
         and len(plan.get("pulldowns", [])) == 4, "Expected reviewed N8R8 UART and locked four-channel J2")
    bindings = {r["symbol"]: r["net"] for r in spec["interface_bindings"]}
    need(bindings == {f"OUTPUT_{i}": f"out_{i}" for i in range(1, 5)}, "Unreviewed channel mapping")
    plan["parts"][0]["lcsc_id"] = "C2913201"
    for i in range(1, 5):
        pins = plan["nets"][f"OUT_{i}"]
        need(pins[1:] == [f"J2.{i}", f"R{i+2}.1"], "J2 or pulldown order changed")
    return plan


def revision_plans(baseline, candidate, *, pcb=False):
    """Allow only an internal permutation. No inferred permission or unlock."""
    changes = compare_specs(baseline, candidate)
    need(changes["status"] == "change_ready", "Baseline rejected: " +
         (", ".join(f["code"] for f in changes["findings"]) or changes["status"]))
    if "expansion" in baseline:
        from .devkit_board import address_plans
        return address_plans(baseline, candidate, changes)
    need({c["collection"] for c in changes["changes"]} == {"nets", "interface_bindings"},
         "Only controller pin reassignment within existing nets is supported")
    plans = [reviewed_controller_plan(spec) for spec in (baseline, candidate)]
    before, after = plans
    for p in plans:
        p["pin_nets"] = {a["module_pin"]: a["net"] for a in p["assignments"]}
    need(before["pin_nets"].keys() == after["pin_nets"].keys()
         and before["pin_nets"] != after["pin_nets"], "Not an internal GPIO permutation")
    if pcb:
        need(before["pin_nets"] == dict(zip("4567", ("OUT_1", "OUT_2", "OUT_3", "OUT_4")))
             and after["pin_nets"] == dict(zip("4567", ("OUT_3", "OUT_2", "OUT_1", "OUT_4"))),
             "No reviewed local copper path for this permutation")
    return before, after, changes


def tree_hashes(path):
    result = {}
    for entry in sorted(path.rglob("*")):
        need(not entry.is_symlink() and not getattr(entry, "is_junction", lambda: False)()
             and entry.resolve().is_relative_to(path.resolve()), "Linked project entry is unsupported")
        if entry.is_file():
            result[entry.relative_to(path).as_posix()] = sha(entry)
    return result


def check_files(manifest, files):
    expected = {manifest.name, SCH, PCB, "eprj3-intro.md", "panel/Panel1.epan2",
                "pcb/PCB1.epcb2", "sch/Schematic1/Schematic1.ecfg",
                "sch/Schematic1_1/P1.esch2", "sch/Schematic1_1/Schematic1_1.ecfg"}
    need(set(files) == expected, "Expected only the nine reviewed native project files")


def project_ids(manifest):
    obj = read_json(manifest)
    need(obj["format"] == "folder" and manifest.stem == obj["name"], "Not the named eprj3 folder project")
    profile = obj["profile"]

    def one(name, condition):
        hits = [v for k, v in profile[name].items() if v["uuid"] == k and condition(v)]
        need(len(hits) == 1, "Missing or ambiguous project document: " + name)
        return hits[0]

    schematic = one("schematics", lambda v: v["name"] == "Schematic1")
    page = one("sheets", lambda v: v["schematic_uuid"] == schematic["uuid"])
    board = one("pcbs", lambda v: v["board"] == schematic["board"])
    need(page["title"] == "P1" and board["title"] == "PCB2", "Unsupported document layout")
    return {"schematicId": schematic["uuid"], "pageId": page["uuid"], "pcbId": board["uuid"]}


def check_manifest(source, target, ids, pcb):
    a, b = read_json(source), read_json(target)
    allowed = [("schematics", ids["schematicId"]), ("sheets", ids["pageId"])]
    if pcb:
        allowed.append(("pcbs", ids["pcbId"]))
    for section, key in allowed:
        for obj in (a, b):
            row = obj["profile"][section][key]
            for field in ("version", "updateTime"):
                row.pop(field, None)
    need(a == b, "Editor changed an unrelated project setting or document")


def document(path, kind, expected_id):
    """Retain every embedded library byte and unrelated record, including tombstones."""
    records, prefix = {}, hashlib.sha256()
    in_doc = False
    for line in path.read_bytes().splitlines(keepends=True):
        header, body = line.decode("utf-8-sig").rstrip("\r\n").split("||", 1)
        h = json.loads(header)
        if h["type"] == "DOCHEAD":
            need(not in_doc, "Expected target as the final document")
            value = json.loads(body.removesuffix("|"))
            in_doc = value["docType"] == kind
            if in_doc:
                need(value["uuid"] == expected_id and value["editVersion"] == "4.1.126",
                     "Saved document identity or edit version mismatch")
        if not in_doc:
            prefix.update(line)
            continue
        key = (h["type"], h.get("id"))
        need(key not in records, "Ambiguous primitive identity")
        if body.startswith("|"):
            need(body == "|", "Unknown native tombstone")
            value = None
        else:
            value = json.loads(body.removesuffix("|"))
        if h["type"] == "DOCHEAD":
            for k in ("client", "updateTime", "version"):
                value.pop(k, None)
        records[key] = value
    need(in_doc, "Missing native " + kind)
    records["embedded", None] = prefix.hexdigest()
    return records


def verify_export(data, plan, *, pcb=False):
    """Check all pins, even unconnected ones; match MPN+C, unique identity and footprint."""
    if not pcb and plan["recipe"] != "devkitc-lm75b-v1":
        verify_uart_export(plan["uart"], data)
    expected = {p["designator"]: p for p in plan["parts"]}
    result, actual = {}, {}
    for c in data["components"].values():
        props = c["props"]
        ref = props["Designator"]
        need(ref not in result and ref in expected, "Unexpected or duplicate component: " + ref)
        part = expected[ref]
        need(props["Manufacturer Part"] == part["expected"]["manufacturer_part"]
             and props["Supplier Part"] == part["lcsc_id"] and props["Add into BOM"] == "yes",
             "Incorrect MPN, C number or BOM inclusion: " + ref)
        result[ref] = {k: props[k] for k in ("Unique ID", "Footprint", "Device", "Manufacturer Part", "Supplier Part")}
        need(all(result[ref].values()), "Missing component identity: " + ref)
        pins = part["expected"]["pins"]
        need(set(pins) == set(c["pinInfoMap"]), "Pin set differs: " + ref)
        for number, p in c["pinInfoMap"].items():
            need(p["number"] == number and (pcb or p["name"] == pins[number]), "Physical pin mismatch: " + ref)
            if p["net"]:
                actual.setdefault(p["net"], []).append(ref + "." + number)
    need(set(result) == set(expected) and len({p["Unique ID"] for p in result.values()}) == len(result),
         "Incomplete or duplicate component identities")
    need({k: sorted(v) for k, v in actual.items()} == {k: sorted(v) for k, v in plan["nets"].items()},
         "Actual networks differ from planned pin assignments")
    return result


def schematic_edits(records, geometry, before, after):
    """Match the actual symbol pin to one simple wire, never replace net names globally."""
    edits = []
    for pin, old in before["pin_nets"].items():
        new = after["pin_nets"][pin]
        if new == old:
            continue
        pins = [p for p in geometry if p["pinNumber"] == pin]
        need(len(pins) == 1 and pins[0]["pinName"] == before["parts"][0]["expected"]["pins"][pin],
             "Missing or ambiguous U1 pin geometry")
        x, y = pins[0]["x"], pins[0]["y"]
        segments = [v for (kind, _), v in records.items() if kind == "LINE" and v and
                    (x, y) in ((v["startX"], v["startY"]), (v["endX"], v["endY"]))]
        need(len(segments) == 1, "Ambiguous wire at U1." + pin)
        s = segments[0]
        wire = s["lineGroup"]
        need(sum(1 for (k, _), v in records.items() if k == "LINE" and v and v.get("lineGroup") == wire) == 1,
             "Only single-segment pin stubs supported")
        props = records["WIRE", wire]
        attrs = [(key, v) for (k, key), v in records.items()
                 if k == "ATTR" and v and v.get("parentId") == wire and v.get("key") == "NET"]
        need(len(attrs) == 1 and attrs[0][1]["value"] == old and attrs[0][1]["valueVisible"] is True,
             "Expected one visible, matching NET attribute at U1." + pin)
        need(not any(v.get("locked") or v.get("groupId") for v in (props, s, attrs[0][1])),
             "Cannot change locked or grouped wire: " + wire)
        edits.append({"pin": pin, "wire": wire, "attribute": attrs[0][0], "from": old, "to": new,
                      "line": [s[k] for k in ("startX", "startY", "endX", "endY")]})
    prefix = "U1:" if before.get("recipe") == "devkitc-lm75b-v1" else "J2:"
    texts = [(key, v) for (k, key), v in records.items() if k == "TEXT" and v and v["value"].startswith(prefix)]
    need(len(texts) == 1 and texts[0][1]["value"] in ((LEGACY_CAPTION,) if prefix == "J2:" else ()) + (before["output_caption"],)
         and not texts[0][1].get("locked") and not texts[0][1].get("groupId"),
         f"Missing, custom, locked or ambiguous {prefix[:2]} caption; manual review required")
    return {"wires": edits, "caption": {"id": texts[0][0], "from": texts[0][1]["value"],
                                        "to": after["output_caption"]}}


def check_schematic(original, revised, edits):
    expected = deepcopy(original)
    changes = {("ATTR", w["attribute"]): w for w in edits["wires"]}
    changes["TEXT", edits["caption"]["id"]] = edits["caption"]
    for key, edit in changes.items():
        row = expected[key]
        need(row["value"] == edit["from"], "Baseline primitive changed")
        row["value"] = edit["to"]
        # Editor serialization removes an empty group and reindexes NET labels.
        if row.get("groupId") == "" and "groupId" not in revised[key]:
            del row["groupId"]
        if key[0] == "ATTR" and revised[key].get("zIndex") == 3:
            row["zIndex"] = 3
    need(expected == revised, "Unplanned saved schematic change (primitive, annotation, library or metadata)")
    return [{"id": key, "content": v["value"], "x": v["x"], "y": v["y"]}
            for (k, key), v in revised.items() if k == "TEXT" and v and (k, key) not in changes]


def paths(routes):
    return Counter((net, *a, *b) for net, points in routes.items() for a, b in zip(points, points[1:]))


def segment(row):
    return tuple(row[k] for k in ("netName", "startX", "startY", "endX", "endY"))


def route_plan(records):
    # Fingerprint includes the embedded library, positions, pads, every track, rules,
    # pours and silkscreen. A user may additionally lock components, never routes.
    frozen = []
    for (kind, key), v in records.items():
        if kind == "COMPONENT":
            need(type(v.get("locked")) is bool, "Invalid placement lock")
            v = {k: val for k, val in v.items() if k != "locked"}
        frozen.append([kind, key, v])
    need(hashlib.sha256(dump(frozen)).hexdigest() ==
         "69467d0c0dac7300bd37452aeffdb598ecc235bb35a117b7fcf5c843fde5baa1",
         "Unreviewed source PCB layout; do not reuse the local copper patch")
    wanted = paths(OLD)
    remove = {key: v for (kind, key), v in records.items()
              if kind == "LINE" and v and segment(v) in wanted}
    need(Counter(map(segment, remove.values())) == wanted
         and all(not v["locked"] and v["layerId"] == 1 and v["width"] == 10 for v in remove.values()),
         "Missing, locked or ambiguous escape geometry")
    return {"remove": remove, "routes": NEW}


def check_pcb(original, revised, patch, u1, *, expansion=False):
    """Only selected U1 pads, local tracks and recalculated fill polygons may change."""
    expected = deepcopy(original)
    changes = {"7": ("GND", "VDD33")} if expansion else {"4": ("OUT_1", "OUT_3"), "6": ("OUT_3", "OUT_1")}
    changed_pads = {}
    for (kind, key), v in original.items():
        if kind == "PAD_NET":
            _, ref, number, _ = json.loads(key)
            if ref == u1 and number in changes:
                old, new = changes[number]
                need(v["padNet"] == old, "Source pad assignment differs")
                expected[kind, key]["padNet"] = new
                changed_pads[number] = new
        elif kind == "POURED":
            need(set(revised[kind, key]) == {"pourFill"} and revised[kind, key]["pourFill"], "Missing rebuilt copper")
            expected[kind, key] = revised[kind, key]
    need(changed_pads.keys() == changes.keys(), "Missing required U1 pad changes")
    for key in patch["remove"]:
        expected["LINE", key] = None  # native deletion tombstone
    added = {}
    for kind, key in revised.keys() - original.keys():
        v = revised[kind, key]
        need(kind == "LINE", "Unexpected new PCB primitive: " + kind)
        need(v and v["layerId"] == 1 and v["width"] == 10 and v["locked"] is False
             and not v["groupId"] and not v["partitionId"], "Wrong copper layer, width, group or lock")
        added[key] = v
        expected[kind, key] = v
    need(paths(patch["routes"] if expansion else NEW) == Counter(map(segment, added.values())), "Saved copper paths differ from reviewed patch")
    need(expected == revised, "Unplanned PCB mutation (including placement, lock, other route, rule or library)")
    return {"pads": changed_pads, "removed": sorted(patch["remove"]), "added": sorted(added),
            "retained_tracks": sum(1 for (k, key), v in original.items()
                                   if k == "LINE" and v and key not in patch["remove"]),
            "locked_components": [key for (k, key), v in original.items() if k == "COMPONENT" and v["locked"]]}
