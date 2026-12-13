"""JLCEDA Pro: create the reviewed daughterboard in a new copy of a checked schematic."""

import hashlib
import runpy
import shutil
from pathlib import Path

from .devkit import RECIPE
from .eda_runner import Client, EdaError
from .native_revision import (
    PCB,
    SCH,
    check_files,
    document,
    project_ids,
    tree_hashes,
    verify_export,
)
from .planner import build_plan
from .production import dump, need, read_json, sha, write_json
from .revise import (
    board_readback,
    check_tables,
    editor,
    export_files,
    pcb_checks,
    schematic,
)

PLACEMENTS = {
    "U1": [500, 505, 0],
    "J1": [450, 125, 0],
    "R1": [325, 255, 0],
    "R2": [625, 255, 180],
    "C1": [300, 611.5, 180],
}
STRAP = {"GND": [[475, 611.5], [525, 611.5]], "VDD33": [[475, 611.5], [425, 611.5]]}


def layout(plan):
    net = plan["pin_nets"]["7"]
    return {
        "placements": PLACEMENTS,
        "nets": plan["nets"],
        "tracks": [
            ["SDA", 10, [[400, 125], [400, 255], [400, 285], [425, 310], [425, 398.5]]],
            ["SDA", 10, [[354.7, 255], [400, 255]]],
            ["SCL", 10, [[500, 125], [500, 255], [500, 285], [475, 310], [475, 398.5]]],
            ["SCL", 10, [[595.3, 255], [500, 255]]],
            [
                "VDD33",
                16,
                [
                    [300, 125],
                    [295.3, 129.7],
                    [295.3, 255],
                    [295.3, 499.2],
                    [327.6, 531.5],
                    [327.6, 611.5],
                    [425, 611.5],
                ],
            ],
            [
                "VDD33",
                16,
                [[300, 125], [300, 85], [331, 54], [690, 54], [715, 79], [715, 220], [680, 255], [654.7, 255]],
            ],
            [net, 10, STRAP[net]],
            ["GND", 14, [[525, 611.5], [575, 611.5], [630, 611.5]]],
            ["GND", 14, [[575, 398.5], [630, 398.5]]],
            ["GND", 14, [[272.4, 611.5], [220, 611.5]]],
        ],
        "vias": [[630, 611.5], [630, 398.5], [220, 611.5], [65, 200], [835, 200], [65, 690], [835, 690]],
        "labels": {"J1": [180, 125], "R1": [220, 255], "R2": [745, 255], "C1": [150, 612], "U1": [695, 545]},
        "silk": [
            [300, 43, "3V3", 27],
            [400, 43, "SDA", 27],
            [500, 43, "SCL", 27],
            [600, 43, "GND", 27],
            [450, 770, "TEMP  /  LM75B", 48],
            [175, 460, "I2C", 37],
            [755, 460, "3V3", 37],
        ],
    }


def address_plans(baseline, candidate, changes):
    before, after = build_plan(baseline), build_plan(candidate)
    need(
        before["recipe"] == after["recipe"] == RECIPE
        and [p["i2c"]["address"] for p in (before, after)] == [0x48, 0x49],
        "Expected 0x48 to 0x49 strap revision",
    )
    allowed = {
        ("facts", "a0"),
        ("facts", "address_7bit"),
        ("facts", "reserved_addresses"),
        ("pins", "sensor_7"),
        ("nets", "GND"),
        ("nets", "VDD33"),
    }
    need(
        {(c["collection"], c["id"]) for c in changes["changes"]} <= allowed
        and not changes["binding_changes"]
        and not changes["contact_changes"],
        "Only LM75B A0 strap change supported",
    )
    return before, after, changes


def components(records):
    attrs = {}
    for (kind, _), v in records.items():
        if kind == "ATTR" and v:
            a = attrs.setdefault(v["parentId"], {})
            need(v["key"] not in a, "Duplicate native attribute: " + v["key"])
            a[v["key"]] = v["value"]
    result = {}
    for (kind, key), v in records.items():
        if kind == "COMPONENT" and v:
            a = attrs[key]
            name = a.get("Designator", "")
            need(name not in result, "Duplicate native component")
            result[name] = (key, v, a)
    return result


def sheet_identity(records, plan):
    # Positions below are the pin ends of the five library symbols in the reviewed layout.
    pins = {
        "U1": [(635, 500), (635, 490), None, (635, 470), (715, 470), (715, 480), (715, 490), (715, 500)],
        "J1": [(295, 500), (295, 490), (295, 480), (295, 470)],
        "R1": [(450, 640), (490, 640)],
        "R2": [(700, 640), (740, 640)],
        "C1": [(935, 485), (975, 485)],
    }
    parts = components(records)
    need(set(parts) == set(pins) | {""}, "Unexpected schematic components or drawing frame")
    for p in plan["parts"]:
        ref = p["designator"]
        _, placement, attrs = parts[ref]
        need(
            [placement[k] for k in ("x", "y", "rotation", "isMirror")] == [p["x"], p["y"], 0, False]
            and attrs["Supplier Part"] == p["lcsc_id"]
            and attrs["Manufacturer Part"] == p["expected"]["manufacturer_part"],
            "Unexpected symbol: " + ref,
        )
    need(
        [v["value"] for (k, _), v in records.items() if k == "TEXT" and v and v["value"].startswith("U1:")]
        == [plan["output_caption"]],
        "Wrong schematic address caption",
    )
    texts = [[v["value"], v["x"], v["y"]] for (k, _), v in records.items() if k == "TEXT" and v]
    need(all(texts.count(t) == 1 for t in plan["annotations"]), "Missing or stale assembly annotation")
    nets = {
        v["parentId"]: v["value"] for (k, _), v in records.items() if k == "ATTR" and v and v["key"] == "NET"
    }
    lines = [v for (k, _), v in records.items() if k == "LINE" and v]
    wires = {i for (k, i), v in records.items() if k == "WIRE" and v}
    need(
        len(lines) == len(nets) == len(wires) == 17 and set(nets) == wires == {v["lineGroup"] for v in lines},
        "Expected 17 labelled pin stubs",
    )
    for net, ends in plan["nets"].items():
        for end in ends:
            ref, number = end.split(".")
            x, y = pins[ref][int(number) - 1]
            right = (ref == "U1" and int(number) >= 5) or (ref in ("R1", "R2", "C1") and number == "2")
            expected = (x, y, x + (45 if right else -45), y)
            need(
                sum(
                    tuple(v[k] for k in ("startX", "startY", "endX", "endY")) == expected
                    and nets[v["lineGroup"]] == net
                    for v in lines
                )
                == 1,
                "Native schematic wire: " + end,
            )
    return parts


def trace(net, x1, y1, x2, y2, width):
    """JLCEDA can reverse either side of a T-junction when saving a new board."""
    return net, width, *sorted(((x1, y1), (x2, y2)))


def layout_identity(records, plan):
    from collections import Counter

    from .native_revision import segment

    job = layout(plan)
    parts = components(records)
    need(set(parts) == set(PLACEMENTS), "Wrong daughterboard population")
    for ref, (key, v, a) in parts.items():
        need(
            [v[k] for k in ("x", "y", "angle")] == PLACEMENTS[ref]
            and v["layerId"] == 1
            and not v["pinSwap"]
            and (ref != "J1" or v["locked"] is True),
            "Changed placement/lock: " + ref,
        )
    labels = [v for (k, _), v in records.items() if k == "ATTR" and v and v["key"] == "Designator"]
    markings = [v for (k, _), v in records.items() if k == "STRING" and v]
    need(
        len(labels) == 5
        and all(
            v["valueVisible"] is True
            and not v["keyVisible"]
            and job["labels"][v["value"]] == [v["x"], v["y"]]
            and v["fontSize"] == 36
            for v in labels
        )
        and all(
            v["layerId"] == 3
            and v["angle"] == 0
            and v["strokeWidth"] == 5
            and not v["reverse"]
            and not v.get("mirror")
            for v in labels + markings
        )
        and sorted([v["x"], v["y"], v["text"], v["fontSize"]] for v in markings) == sorted(job["silk"]),
        "Wrong header, silkscreen or part label",
    )
    vias = [v for (k, _), v in records.items() if k == "VIA" and v]
    need(
        sorted([[v["centerX"], v["centerY"]] for v in vias]) == sorted(job["vias"])
        and all(
            (v["netName"], v["holeDiameter"], v["viaDiameter"], v["viaType"]) == ("GND", 12, 26, "NORMAL")
            for v in vias
        ),
        "Unreviewed expansion via layout",
    )
    outline = [v for (k, _), v in records.items() if k == "POLY" and v]
    need(
        len(outline) == 1
        and outline[0]["layerId"] == 11
        and outline[0]["width"] == 4
        and outline[0]["path"] == [0, 0, "L", 0, 850, 900, 850, 900, 0, 0, 0],
        "Expansion outline changed",
    )
    pours = [v for (k, _), v in records.items() if k == "POUR" and v]
    need(
        sorted(v["layerId"] for v in pours) == [1, 2]
        and all(
            v["netName"] == "GND"
            and v["path"] == [[16, 16, "L", 16, 834, 884, 834, 884, 16, 16, 16]]
            and not v["keepIsland"]
            and v["pourType"]["pourType"] == "SOLID"
            for v in pours
        ),
        "Expansion copper pour changed",
    )
    wanted = Counter(
        trace(net, *start, *end, width)
        for net, width, points in job["tracks"]
        for start, end in zip(points, points[1:])
    )
    actual = {key: v for (k, key), v in records.items() if k == "LINE" and v and v["layerId"] in (1, 2)}
    need(
        wanted == Counter(trace(*segment(v), v["width"]) for v in actual.values())
        and all(v["layerId"] == 1 for v in actual.values()),
        "Unreviewed source expansion copper",
    )
    return actual


def address_patch(records, before):
    from .native_revision import segment

    actual = layout_identity(records, before)
    (row,) = [
        (k, v)
        for k, v in actual.items()
        if trace(*segment(v), v["width"]) == trace("GND", *STRAP["GND"][0], *STRAP["GND"][1], 10)
    ]
    need(not row[1]["locked"] and not row[1]["groupId"] and not row[1]["partitionId"], "Locked A0 strap")
    return {"remove": dict([row]), "routes": {"VDD33": STRAP["VDD33"]}}


def check_preview_tools():
    """An editable expansion release always includes both CAM and the PNG for its test bench."""
    try:
        from PIL import Image, ImageDraw

        from . import devkit_cam
    except ImportError as error:
        raise ValueError("Install Shapely and Pillow before creating or revising an expansion PCB") from error
    need(
        hasattr(Image, "Resampling") and callable(ImageDraw.Draw) and callable(devkit_cam.render),
        "Expansion PCB preview requires compatible Shapely and Pillow (>=9.1)",
    )


def create(spec, generated, executable, output):
    plan = build_plan(spec)
    need(plan["recipe"] == RECIPE, "Unsupported daughterboard profile")
    generated = Path(generated).resolve(strict=True)
    output = Path(output).resolve()
    src = generated / "project"
    report = read_json(generated / "generation-report.json")
    need(
        not output.is_relative_to(generated)
        and read_json(generated / "input.json") == spec
        and report["input_sha256"] == sha(generated / "input.json")
        and report["status"] == "schematic_verified"
        and report["session_cleanup"] == "passed",
        "Mismatched or unverified generated schematic",
    )
    stored = read_json(generated / "plan.json")
    # Earlier 0.15 experiments stored the same 100 mm annotations only in P1.
    # sheet_identity below still verifies the actual native text and positions.
    if "annotations" not in stored:
        stored["annotations"] = plan["annotations"]
    need(
        report["recipe"] == plan["recipe"]
        and report["cli_version"] == plan["tested_cli"]
        and report["format_summary"]["error"] == 0
        and all(
            report["checks"][k] == "passed"
            for k in ("library_identity", "eda", "schematic_drc", "reopen", "saved_output_caption")
        )
        and dump(stored) == dump(plan),
        "Wrong source recipe or incomplete schematic evidence",
    )
    files = tree_hashes(src)
    name = report["manifest"]
    need(name == Path(name).name and name.endswith(".eprj3") and PCB not in files, "Not a fresh schematic")
    check_files(src / name, {**files, PCB: ""})
    info = read_json(src / name)["profile"]
    (sch,) = [v for v in info["schematics"].values() if v["name"] == "Schematic1" and not v["board"]]
    ids = {"schematicId": sch["uuid"], "pageId": report["page_id"]}
    need(info["sheets"][ids["pageId"]]["schematic_uuid"] == sch["uuid"], "Wrong source sheet")
    parts = verify_export(read_json(generated / "exports/netlist.enet"), plan)
    symbols = sheet_identity(document(src / SCH, "SCH_PAGE", ids["pageId"]), plan)
    need(
        parts == report["parts"]
        and all(symbols[ref][2]["Unique ID"] == props["Unique ID"] for ref, props in parts.items()),
        "Wrong source schematic identity",
    )
    check_tables(generated / "exports", parts)
    check_preview_tools()
    output.mkdir(parents=True, exist_ok=False)
    initial = output / "editor-project"
    shutil.copytree(src, initial)
    manifest = initial / name
    log = {
        "status": "running",
        "sessions": [],
        "documents": ids,
        "cli_version": plan["tested_cli"],
        "source_sha256": files,
        "manifest": name,
        "user": "pending",
        "production": "blocked",
        "physical": "not_run",
    }
    try:
        client = Client(executable, output / "evidence")
        write_json(output / "plan.json", plan)
        write_json(output / "input.json", spec)
        job = layout(plan)
        write_json(output / "layout.json", job)
        with editor(client, manifest, ids, log, "import") as run:
            need(schematic(run("confirm-source"), plan) == parts, "Editor differs from schematic")
            args = dict(
                job,
                path=manifest.as_posix(),
                schematicId=sch["uuid"],
                projectId=hashlib.sha256(str(initial).encode()).hexdigest(),
            )
            result = run("layout", operation=Path(__file__).with_name("eda") / "temperature.js", **args)
            write_json(output / "placement.json", result)
            ids["pcbId"] = result["pcbId"]
            need(result["drc"]["state"] == "passed", "Nonempty initial DRC; inspect placement.json")
        need(project_ids(manifest) == ids, "Missing saved PCB association")
        finalize(output, client, log, plan, parts)
        log["original_unchanged"] = tree_hashes(src) == files
        write_json(output / "board-report.json", log)
        from .devkit_firmware import verify_hardware

        verify_hardware(spec, output)
    except Exception as error:
        log.update(status="failed", error=str(error))
        raise EdaError(str(error)) from error
    finally:
        log["original_unchanged"] = tree_hashes(src) == files
        if not log["original_unchanged"]:
            log.update(status="failed", error="Source project changed during layout")
        write_json(output / "board-report.json", log)
        need(log["original_unchanged"], "Source project changed during layout")
    return log


def finalize(output, client, log, plan, parts):
    initial, project = output / "editor-project", output / "project"
    raw = initial / PCB
    version = log["cli_version"]
    fmt = client.call("first-format", ["format", "validate", "--file", raw.as_posix(), "--max-problems", "20"])
    log["raw_format"] = fmt["summary"]
    data = raw.read_bytes()
    if not fmt["ok"]:
        errors = [p for p in fmt["problems"] if p["severity"] == "error"]
        need(
            fmt["summary"]["error"] == len(errors) == 5
            and all(
                p["docType"] == "PCB"
                and p["code"] == "SCHEMA_REQUIRED"
                and p["field"] in ("preferenceConfig", "display")
                for p in errors
            ),
            "Unrecognized JLCEDA format errors",
        )
        normalizer = Path(__file__).resolve().parents[1] / "tools/cli-probe/normalize-pcb-config.py"
        # This is our freshly generated document: no named preference was selected.
        data, audit = runpy.run_path(str(normalizer))["normalize"](
            data, client_version=version, preference_config=""
        )
        need(
            audit["change_count"] == 5
            and {c["line"] for c in audit["changes"]} == {p["fileLine"] for p in errors},
            "Compatibility patch not confined to reported records",
        )
        write_json(output / "config-repair.json", audit)
    files = tree_hashes(initial)
    check_files(initial / log["manifest"], files)
    for name in files:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data if name == PCB else (initial / name).read_bytes())
    manifest = project / log["manifest"]
    saved = tree_hashes(project)
    for key, path in (("pcb_format", PCB), ("schematic_format", SCH)):
        result = client.call(
            key, ["format", "validate", "--file", (project / path).as_posix(), "--max-problems", "20"]
        )
        need(result["ok"] and not result["summary"]["error"], "Invalid JLCEDA format: " + key)
        log[key] = result["summary"]
    with editor(client, manifest, log["documents"], log, "reopen") as run:
        r = run("reopened-sheet", export=True)
        need(schematic(r, plan) == parts, "Reopened schematic identity")
        export_files(output / "exports", r)
        need(verify_export(read_json(output / "exports/netlist.enet"), plan) == parts, "Wrong exported netlist")
        check_tables(output / "exports", parts)
        new = run("reopened-pcb", board=True, export=True)
        release = output / "pcb/release"
        log["reopened_pcb"] = board_readback(new, project / PCB, plan, parts, release, "final")
    need(tree_hashes(project) == saved, "Read-only verification modified project")
    log["cam"] = pcb_checks(output, project / PCB, expansion=True)["cam_connectivity"]
    log.update(status="board_verified", project_sha256=saved, calls=client.counter, parts=parts)
