"""Make a buildable firmware copy from a verified daughterboard and its purchased kit profile."""

import shutil
from pathlib import Path

from .devkit import RECIPE
from .native_revision import PCB, verify_export
from .pcb_test import decode_native, native_consistency
from .planner import build_plan
from .production import dump, need, read_json, sha

SOURCE = Path(__file__).resolve().parents[1] / "examples/behavior/devkit-temperature/firmware"
INPUTS = (
    ".gitignore",
    "CMakeLists.txt",
    "boards/kit_n16r8.json",
    "platformio.ini",
    "partitions.csv",
    "sdkconfig.defaults",
    "src/CMakeLists.txt",
    "src/lm75b.h",
    "src/lm75b.c",
    "src/main.c",
)


PCB_INPUTS = {
    "pcb_native": "project/" + PCB,
    "pcb_readback": "pcb/final-readback.json",
    "pcb_netlist": "pcb/release/netlist.enet",
    "fabrication": "pcb/release/fabrication.zip",
    "gerber": "pcb/release/gerber.zip",
}
PROFILE = "devkit-lm75b-4.1.126"
TABLES = [
    "exports/bom.csv",
    "exports/bom-utf8.tsv",
    "pcb/release/bom.tsv",
    "pcb/release/bom-utf8.tsv",
    "pcb/release/placement.tsv",
    "pcb/release/placement-utf8.tsv",
]
HW_FILES = [
    *PCB_INPUTS.values(),
    *TABLES,
    "exports/netlist.enet",
    "exports/schematic.png",
    "pcb-check/target-pcb.png",
    "pcb-check/pcb-test-report.json",
    "pcb-test-manifest.json",
    "pcb/release/ipc356.ipc",
    "input.json",
]


def report_file(hw):
    hits = [n for n in ("board-report.json", "revision-report.json") if (hw / n).is_file()]
    need(len(hits) == 1, "Expected one completed board or revision report")
    return hits[0]


def expansion_tables(hw, board, native):
    """Match both native BOMs and all CPL rows to actual parts and pad 1."""
    import csv

    props = {c["props"]["Designator"]: c["props"] for c in board["components"].values()}
    components = {c["designator"]: c for c in native["components"]}

    def rows(name):
        with (hw / name).open(encoding="utf-16", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            need(len(reader.fieldnames) == len(set(reader.fieldnames)), "Duplicate native table column")
            return list(reader)

    for name in ("exports/bom.csv", "pcb/release/bom.tsv"):
        groups = rows(name)
        need(len(groups) == 4, "Expected four BOM groups")
        for group in groups:
            for ref in group["Designator"].split(","):
                expected = props[ref]
                need(
                    group["Footprint"] == expected["FootprintName"]
                    and group["Supplier"] == expected["Supplier"] == "LCSC"
                    and group["Manufacturer"] == expected["Manufacturer"]
                    and group["Value"] == expected.get("Value", "")
                    and group["Comment"] == (expected.get("Value") or expected["Manufacturer Part"]),
                    "Wrong native BOM details: " + ref,
                )
    for row in rows("pcb/release/placement.tsv"):
        ref = row["Designator"]
        part = components[ref]
        pin = next(p for p in part["pads"] if p["number"] == "1")
        need(
            row["Device"] == props[ref]["DeviceName"]
            and row["Pins"] == str(len(part["pads"]))
            and row["SMD"] == ("No" if ref == "J1" else "Yes")
            and row["Supplier"] == "LCSC"
            and row["Value"] == props[ref].get("Value", "")
            and row["Comment"] == (row["Value"] or props[ref]["Manufacturer Part"])
            and all(
                row[k + " " + axis].endswith("mm")
                and abs(float(row[k + " " + axis][:-2]) - item[axis.lower()] * 0.0254) < 0.00051
                for axis in ("X", "Y")
                for k, item in (("Mid", part), ("Ref", part), ("Pad", pin))
            ),
            "Wrong placement type or pin-1 coordinates: " + ref,
        )


def verify_hardware(data, hw, *, recalculate=False):
    """Match the native folder, exported nets, DRC, BOM, placements and all five PCB inputs."""
    from .devkit_board import components, layout_identity, sheet_identity
    from .native_revision import SCH, check_files, document, project_ids, tree_hashes
    from .revise import check_tables

    hw = Path(hw).resolve(strict=True)
    plan = build_plan(data)
    need(
        plan["recipe"] == RECIPE and dump(read_json(hw / "input.json")) == dump(data),
        "Hardware evidence does not belong to this specification",
    )
    name = report_file(hw)
    log = read_json(hw / name)
    revision = name == "revision-report.json"
    checks = log["checks"] if revision else log
    need(
        log["status"] == ("board_revised" if revision else "board_verified")
        and checks["original_unchanged"] is True
        and log["cli_version"] == plan["tested_cli"]
        and [s["stage"] for s in log["sessions"]]
        == (["baseline", "pcb", "verify"] if revision else ["import", "reopen"])
        and all(s["closed"] is True for s in log["sessions"])
        and checks["pcb_format"]["error"] == checks["schematic_format"]["error"] == 0,
        "Incomplete native board verification",
    )
    project = hw / "project"
    need(
        Path(log["manifest"]).name == log["manifest"] and log["manifest"].endswith(".eprj3"),
        "Invalid project file",
    )
    manifest = project / log["manifest"]
    saved = tree_hashes(project)
    check_files(manifest, saved)
    ids = project_ids(manifest)
    need(
        saved == log["project_sha256"] and ids == log["documents"],
        "Source project differs from validated folder",
    )
    sch = sheet_identity(document(project / SCH, "SCH_PAGE", ids["pageId"]), plan)
    pcb = document(project / PCB, "PCB", ids["pcbId"])
    layout_identity(pcb, plan)
    devices = components(pcb)
    sheet = read_json(hw / "exports/netlist.enet")
    board = read_json(hw / PCB_INPUTS["pcb_netlist"])
    parts = verify_export(sheet, plan)
    need(
        parts == verify_export(board, plan, pcb=True) == log["parts"],
        "Sheet, PCB or verified part identity differs",
    )
    for ref, row in parts.items():
        need(
            all(sch[ref][2][k] == row[k] for k in ("Unique ID", "Device", "Supplier Part", "Manufacturer Part"))
            and devices[ref][1]["attrs"]["Unique ID"] == row["Unique ID"]
            and all(devices[ref][2][k] == row[k] for k in ("Device", "Footprint")),
            "Native schematic and layout disagree: " + ref,
        )
    for artifact in (sheet, board):
        for c in artifact["components"].values():
            p = c["props"]
            expected = next(x["expected"] for x in plan["parts"] if x["designator"] == p["Designator"])
            need(
                p["DeviceName"] == expected["name"]
                and p["Manufacturer"] == expected["manufacturer"]
                and all(p.get(k) == v for k, v in expected["properties"].items()),
                "Device attributes differ from approved catalog",
            )
    hashes = {key: sha(hw / rel) for key, rel in PCB_INPUTS.items()}
    manifest = read_json(hw / "pcb-test-manifest.json")
    expected = [{"role": key, "path": rel, "sha256": hashes[key]} for key, rel in PCB_INPUTS.items()]
    need(
        manifest == {"pcb_test_version": "0.1", "profile": PROFILE, "files": expected},
        "Missing or stale five-file PCB manifest",
    )
    rb = read_json(hw / PCB_INPUTS["pcb_readback"])
    check_tables(hw / "exports", parts)
    check_tables(hw / "pcb/release", parts, rb["components"])
    native = decode_native(project / PCB)
    expansion_tables(hw, board, native)
    from .devkit_probe import check_points

    actual = native_consistency(native, rb, board, expansion=True)
    need(
        all(
            c["unique"] == parts[c["designator"]]["Unique ID"]
            and c["locked"] is devices[c["designator"]][1]["locked"]
            for c in rb["components"]
        ),
        "Editor component identity or placement lock differs",
    )
    check_points(native, hw / PCB_INPUTS["gerber"], hw / "pcb/release/ipc356.ipc")
    report = read_json(hw / "pcb-check/pcb-test-report.json")
    cam = report["cam_connectivity"]
    need(
        report["user_pcb_acceptance"] == "pending"
        and report["physical_board"] == "not_run"
        and report["firmware_on_target_pcb"] == "not_run"
        and report["status"] == "pcb_connectivity_checks_passed"
        and report["profile"] == PROFILE
        and report["pcb_test_version"] == "0.1"
        and report["pcb_uuid"] == native["pcb_uuid"] == ids["pcbId"]
        and report["source_files_sha256"] == hashes
        and report["native_consistency"] == actual == checks["reopened_pcb"]
        and cam["status"] == "passed"
        and cam["address_7bit"] == plan["i2c"]["address"]
        and cam["connected_contacts"] == 17
        and cam["parts"] == 5
        and cam["nets"] == 4
        and cam["plated_holes"] == 11
        and cam["isolated"] == ["U1.3"]
        and cam["manufacturing"] == "blocked"
        and cam["physical_test"] == "not_run"
        and cam == checks.get("cam", cam),
        "Invalid PCB/CAM evidence",
    )
    if recalculate:
        from .devkit_cam import verify

        need(
            verify({k: hw / v for k, v in PCB_INPUTS.items()}, native, rb, board) == cam,
            "Independent CAM calculation differs",
        )
    return plan, sheet, board


def profile(data, sheet, board):
    plan = build_plan(data)
    need(
        plan["recipe"] == RECIPE
        and data["workflow"]["generate_firmware"] is True
        and data["workflow"]["reference_source"] is None
        and data["project"]["mode"] == "codesign",
        "Requires explicit new firmware without reference source",
    )
    need(
        next(f["value"] for f in data["facts"] if f["id"] == data["firmware"]["framework_fact"])
        == "ESP-IDF 5.4 / PlatformIO espressif32 6.10.0",
        "Unsupported expansion firmware framework",
    )
    # This project implements precisely one temperature behavior. A changed
    # requirement must not silently receive the previous canned application.
    facts = {f["id"]: f["value"] for f in data["facts"]}
    behavior = data["functions"][0]
    need(
        [facts[behavior[key + "_fact"]] for key in ("behavior", "failure", "acceptance")]
        == [
            "Ignore first temperature read; sample signed 11-bit temperature every second over I2C.",
            "Report errors, never reuse stale temperature; re-prime on recovery.",
            "Check address conflict, config, first read, negative values, hot recovery, PCB and binary identity.",
        ],
        "Firmware behavior outside the reviewed LM75B implementation",
    )
    need(verify_export(sheet, plan) == verify_export(board, plan, pcb=True), "Sheet/board identity mismatch")
    pins = next(c["pinInfoMap"] for c in board["components"].values() if c["props"]["Designator"] == "U1")
    address = 0x48 | sum((pins[str(7 - n)]["net"] == "VDD33") << n for n in range(3))
    bus = plan["i2c"]
    need(address == bus["address"], "Address strap mismatch")
    return [bus["sda"], bus["scl"], address, bus["frequency_hz"]]


def header(values):
    sda, scl, address, hz = values
    return (
        f"#pragma once\n#define KIT_SDA {sda}\n#define KIT_SCL {scl}\n"
        f"#define LM75B_ADDR 0x{address:02X}\n#define BUS_HZ {hz}\n"
        "#define SAMPLE_MS 1000\n#define SETTLE_MS 250\n"
    )


COMPILED = (
    "firmware.elf",
    "firmware.bin",
    "bootloader.bin",
    "partitions.bin",
    "flasher_args.json",
    "project_description.json",
    "sdkconfig.h",
    "sdkconfig.resolved.txt",
)
BUILD_FILES = [
    "build-environment.json",
    "build-source-hashes.json",
    "merge-map.json",
    "firmware-merged.bin",
    *("compiled/" + n for n in COMPILED),
]
SDK = {
    "components/esp_driver_i2c/i2c_master.c": "faa1ed34c52f4c90dfe1a7f12a98c9d0becab43fd551aa0229dc1e78d2307109",
    "components/esp_driver_i2c/include/driver/i2c_master.h": "96b17307c005d399971c1bad9d86b1cdfe6a79b5849d55d7cc35bef478b47762",
    "components/soc/esp32s3/include/soc/uart_pins.h": "9df8b98293d4dab3b3beb491ca9073347947b3d435facc7504b9a1510951c78b",
}


def verify_build(values, source, build, *, merged=None):
    """Check actual link table, SDK selections and every byte used by the merged image."""
    from .logic_image import merge, verify_merged

    inputs = {n: sha(source / n) for n in (*INPUTS, "src/board_config.h")}
    need(
        inputs == read_json(build / "build-source-hashes.json")
        and all(inputs[n] == sha(SOURCE / n) for n in INPUTS)
        and (source / "src/board_config.h").read_bytes() == header(values).encode(),
        "Firmware source does not match the reviewed driver and board",
    )
    env = read_json(build / "build-environment.json")
    versions = env["package_versions"]
    compiled = build / "compiled"
    need(
        type(env["build_exit_code"]) is int
        and env["build_exit_code"] == 0
        and env["build_source_bytes_unchanged"] is True
        and versions["tool-esptoolpy"] == "1.40501.0"
        and env.get("platform_version", "6.10.0") == "6.10.0"
        and env["sdk_source_hashes"] == SDK
        and versions["framework-espidf"] == "3.50400.0"
        and versions["toolchain-xtensa-esp-elf"] == "14.2.0+20241119"
        and len(env["command"]) == 8
        and env["command"][1:5] == ["-m", "platformio", "run", "--project-dir"]
        and env["command"][-2:] == ["-e", "n16r8"],
        "Unreviewed toolchain/SDK or failed firmware build",
    )
    need(
        {n: sha(compiled / n) for n in COMPILED} == env["output_files_sha256"]
        and {n: (compiled / n).stat().st_size for n in COMPILED} == env["output_files_bytes"],
        "Missing or stale target build output",
    )
    project = read_json(compiled / "project_description.json")
    flash = read_json(compiled / "flasher_args.json")
    need(
        project["target"] == flash["extra_esptool_args"]["chip"] == "esp32s3"
        and project["git_revision"] == "5.4.0"
        and project["project_name"] == "kit_thermometer"
        and project["monitor_baud"] == "115200"
        and flash["flash_settings"] == {"flash_mode": "dio", "flash_size": "16MB", "flash_freq": "80m"}
        and flash["flash_files"]
        == {
            "0x0": "bootloader/bootloader.bin",
            "0x10000": "kit_thermometer.bin",
            "0x8000": "partition_table/partition-table.bin",
        },
        "Wrong target flash configuration",
    )
    txt = (compiled / "sdkconfig.resolved.txt").read_text(encoding="utf-8").splitlines()
    hdr = (compiled / "sdkconfig.h").read_text(encoding="utf-8").splitlines()
    options = dict(row.split("=", 1) for row in (source / "sdkconfig.defaults").read_text().splitlines() if row)
    options.update(
        CONFIG_ESPTOOLPY_FLASHMODE='"dio"',
        CONFIG_ESPTOOLPY_FLASHFREQ='"80m"',
        CONFIG_ESPTOOLPY_FLASHSIZE='"16MB"',
        CONFIG_SPIRAM_SPEED="80",
        CONFIG_ESP_CONSOLE_UART_NUM="0",
        CONFIG_PARTITION_TABLE_OFFSET="0x8000",
    )
    for name, value in options.items():
        need(
            [s for s in txt if s.startswith(name + "=")] == [name + "=" + value]
            and [s for s in hdr if s.startswith("#define " + name + " ")]
            == ["#define " + name + " " + ("1" if value == "y" else value)],
            "SDK setting mismatch: " + name,
        )
    need(
        not any(
            s.startswith(
                (
                    "CONFIG_SPIRAM_IGNORE_NOTFOUND=",
                    "CONFIG_SPIRAM_MODE_QUAD=",
                    "CONFIG_ESPTOOLPY_OCT_FLASH=",
                    "CONFIG_ESP_CONSOLE_USB_CDC=",
                )
            )
            for s in txt
        ),
        "Incompatible flash, PSRAM or console settings",
    )
    image, details = merge(compiled, values, expansion=True)
    need(
        image == (merged or build / "firmware-merged.bin").read_bytes()
        and details == read_json(build / "merge-map.json")
        and details["version"] == project["project_version"],
        "Incorrect merged image or metadata",
    )
    verify_merged((compiled / "firmware.elf").read_bytes(), image, values, expansion=True)
    return details


def prepare(data, hardware, output):
    hw = Path(hardware).resolve(strict=True)
    need(
        not output.resolve().is_relative_to(hw) and not output.resolve().is_relative_to(SOURCE.resolve()),
        "Choose a new directory outside the source and electronics evidence",
    )
    _, sheet, board = verify_hardware(data, hw, recalculate=True)
    values = profile(data, sheet, board)
    output.mkdir(parents=True, exist_ok=False)
    for name in INPUTS:
        (output / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / name, output / name)
    (output / "src/board_config.h").write_bytes(header(values).encode())
    return values
