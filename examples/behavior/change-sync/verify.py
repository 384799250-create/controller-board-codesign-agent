"""Offline verifier for this bounded adaptation, not an arbitrary source analyzer."""
import argparse
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import struct
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from codesign_agent.changes import compare_specs


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def original_guard(evidence):
    baseline = load(evidence / "reference-before.json")
    manifest = load(evidence / "source-manifest.json")
    root = evidence / "reference-source"
    require(len(baseline) == 28, "Reference snapshot count changed")
    require({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} == set(baseline), "Reference file set changed")
    for item in manifest["files"]:
        path = PurePosixPath(item["path"])
        require(not path.is_absolute() and ".." not in path.parts, "Unsafe reference path")
        require(sha(root / path) == item["sha256"] == baseline[item["path"]], "Original reference changed: " + str(path))
    return manifest


def canonical(nets):
    return {k: sorted(v) for k, v in nets.items()}


def verify(evidence, case=None):
    case = case or Path(__file__).resolve().parent
    original = original_guard(evidence)
    expected = load(case / "acceptance.json")
    require(original["commit"] == expected["reference_commit"], "Wrong upstream commit")
    total, hardware = load(case / "design.json"), load(case / "hardware.json")
    baseline = load(case / "baseline.json")
    change = compare_specs(baseline, total)
    require(change["status"] == "change_ready" and all(p["retained"] for p in change["locked_components"]), "Baseline locks or revision changed")
    require({b["symbol"] for b in change["binding_changes"]} == {"OUTPUT_1", "OUTPUT_3"}, "Unexpected interface change scope")
    recorded = load(evidence / "changes-total/change-report.json")
    require(recorded["baseline_input_sha256"] == sha(case / "baseline.json") and recorded["candidate_input_sha256"] == sha(case / "design.json"), "Change evidence points to different inputs")
    # Retain exact v0.1 archived comparisons. v0.2 also reports direction
    # and physical contacts; current locks and actual EDA nets are checked independently.
    bindings = change["binding_changes"]
    if recorded["change_report_version"] == "0.1":
        keys = ("net", "controller_pin", "component", "physical_pin")
        bindings = [{"symbol": row["symbol"],
                     **{side: {key: row[side][key] for key in keys} for side in ("before", "after")}}
                    for row in bindings]
    else:
        require(recorded["change_report_version"] == change["change_report_version"], "Unknown change report version")
    require(recorded["binding_changes"] == bindings and recorded["required_actions"] == change["required_actions"], "Change evidence is stale")
    workflow = total["workflow"]
    require(total["project"]["mode"] == "adapt_firmware" and workflow["generate_firmware"] is True,
            "Adaptation must deliver firmware")
    require(workflow["reference_source"] == "reference_console" and workflow["reference_modification"] == "allowed",
            "New working-copy modification permission missing")
    require(total["firmware"] == {"framework_fact": "framework"}, "Firmware contract missing")
    handoff = load(case / "handoff.json")
    for key in handoff["unchanged_fields"]:
        require(total[key] == hardware[key], "Hardware projection dropped shared requirements: " + key)
    require(hardware["project"]["mode"] == "hardware_only" and hardware["firmware"] is None
            and hardware["workflow"] == {**workflow, "generate_firmware": False}, "Bad hardware subtask")
    generated = evidence / expected["generated_directory"]
    report = load(generated / "generation-report.json")
    require(report["status"] == "schematic_verified" and report["part_count"] == 13, "Hardware did not pass")
    for key in ("library_identity", "runtime_match", "eda", "schematic_drc", "reopen"):
        require(report["checks"][key] == "passed", "Missing hardware check: " + key)
    require(all(report["checks"][k] == "not_run" for k in ("firmware_build", "pcb", "hardware_test")), "Hardware report improperly claims parent checks")
    require(report["session_cleanup"] == "passed", "EDA session cleanup missing")
    contract = load(generated / "resolved-plan.json")["contract"]
    require(contract["workflow"] == hardware["workflow"] and contract["firmware"] is None, "Reference choice lost in plan")
    gate = load(generated / "change-report.json")
    require(gate["status"] == "change_ready" and gate["checks"]["baseline_locks"] == "passed"
            and gate["baseline_input_sha256"] == sha(case / "baseline-hardware.json")
            and gate["candidate_input_sha256"] == sha(case / "hardware.json"), "Generated project lacks matching baseline gate")
    require(load(generated / "input.json") == hardware, "Generated spec differs from revision")
    exported = load(generated / "exports/netlist.enet")
    components = list(exported["components"].values())
    nets = {}
    for c in components:
        for pin in c["pinInfoMap"].values():
            if pin["net"]:
                nets.setdefault(pin["net"], []).append(c["props"]["Designator"] + "." + pin["number"])
    require(len(components) == 13 and canonical(nets) == canonical(expected["nets"]), "Actual EDA wiring changed")
    old_nets = {}
    for c in load(evidence / "baseline-artifacts/netlist.enet")["components"].values():
        for pin in c["pinInfoMap"].values():
            if pin["net"]:
                old_nets.setdefault(pin["net"], []).append(c["props"]["Designator"] + "." + pin["number"])
    require(set(old_nets) == set(nets) and {n for n in nets if sorted(nets[n]) != sorted(old_nets[n])} == {"OUT_1", "OUT_3"}, "Actual electrical delta differs from request")
    module = next(c for c in components if c["props"]["Designator"] == "U1")
    require(module["props"]["Manufacturer Part"] == expected["model"], "Wrong module")
    reopens = list((generated / "evidence").glob("*-verify-reopened.json"))
    require(len(reopens) == 1, "Missing actual reopen")
    reopened = load(reopens[0])["value"]
    require(reopened["passed"] is True and reopened["drc"] == [] and canonical(reopened["actualNets"]) == canonical(nets), "Reopen did not match")
    with (evidence / "validation/interfaces.csv").open(encoding="utf-8-sig", newline="") as handle:
        csv_bindings = {row["interface_symbols"]: (row["net"], row["pin_name"])
                        for row in csv.DictReader(handle) if row["interface_symbols"]}
    pins_by_id = {pin["id"]: pin for pin in total["pins"]}
    require(csv_bindings == {b["symbol"]: (b["net"], pins_by_id[b["controller_pin"]]["name"])
                             for b in total["interface_bindings"]}, "Exported interface table is stale")
    firmware = case / "firmware"
    header = (firmware / "src/board_config.h").read_text(encoding="utf-8")
    macros = dict(re.findall(r"^#define (BOARD_\w+) (\d+)$", header, flags=re.M))
    pins = {p["id"]: p for p in total["pins"]}
    for binding in total["interface_bindings"]:
        require(macros.get("BOARD_" + binding["symbol"] + "_GPIO") == pins[binding["controller_pin"]]["name"][4:], "Code pin differs from contract")
    require([macros.get("BOARD_OUTPUT_" + str(i) + "_GPIO") for i in range(1, 5)] == ["6", "5", "4", "7"], "Wrong output pins")
    require([macros.get(k) for k in ("BOARD_UART_TX_GPIO", "BOARD_UART_RX_GPIO", "BOARD_UART_BAUD")] == ["43", "44", "115200"], "Wrong UART constants")
    config = dict(line.split("=", 1) for line in (evidence / "compiled/sdkconfig.resolved.txt").read_text(encoding="utf-8").splitlines() if line and not line.startswith("#") and "=" in line)
    for key, value in {"CONFIG_IDF_TARGET": '"esp32s3"', "CONFIG_ESPTOOLPY_FLASHSIZE_4MB": "y",
                       "CONFIG_ESPTOOLPY_FLASHMODE_DIO": "y", "CONFIG_ESPTOOLPY_FLASHFREQ_40M": "y",
                       "CONFIG_ESP_CONSOLE_UART_DEFAULT": "y", "CONFIG_ESP_CONSOLE_UART_NUM": "0",
                       "CONFIG_ESP_CONSOLE_UART_BAUDRATE": "115200", "CONFIG_ESP_CONSOLE_SECONDARY_NONE": "y",
                       "CONFIG_CONSOLE_STORE_HISTORY": "y"}.items():
        require(config.get(key) == value, "Actual SDK mismatch: " + key)
    require(config.get("CONFIG_SPIRAM") != "y", "PSRAM was not requested in this adaptation")
    environment = load(evidence / "build-environment.json")
    require(environment["build_exit_code"] == 0 and set(environment["created"]) == set(environment["removed"]), "Build failed or temporary mappings leaked")
    for name, digest in environment["output_files_sha256"].items():
        require(sha(evidence / "compiled" / name) == digest, "Compiled artifact changed: " + name)
    image = (evidence / "compiled/firmware.bin").read_bytes()
    require(len(image) > 24 and image[0] == 0xe9 and image[2] == 2 and image[3] == 0x20
            and int.from_bytes(image[12:14], "little") == 9, "Wrong ESP32-S3/4MiB/DIO/40MHz image")
    elf = (evidence / "compiled/firmware.elf").read_bytes()
    require(elf[:6] == b"\x7fELF\x01\x01" and int.from_bytes(elf[18:20], "little") == 94, "Wrong Xtensa ELF")
    partitions = {}
    data = (evidence / "compiled/partitions.bin").read_bytes()
    for offset in range(0, len(data), 32):
        magic = int.from_bytes(data[offset:offset+2], "little")
        if magic == 0xebeb:
            require(hashlib.md5(data[:offset]).digest() == data[offset+16:offset+32], "Partition checksum mismatch")
            break
        if magic != 0x50aa:
            break
        _, kind, subtype, start, size, name, _ = struct.unpack("<HBBII16sI", data[offset:offset+32])
        partitions[name.rstrip(b"\0").decode()] = {"offset": start, "size": size}
    require(partitions == {"nvs": {"offset": 0x9000, "size": 0x6000}, "phy_init": {"offset": 0xf000, "size": 0x1000},
                           "factory": {"offset": 0x10000, "size": 0x180000}, "storage": {"offset": 0x190000, "size": 0x100000}}, "Actual partition table differs from adaptation")
    require(len(image) <= partitions["factory"]["size"] and max(v["offset"]+v["size"] for v in partitions.values()) <= 4194304, "Image/partitions exceed configured capacity")
    provenance = load(case / "upstream-map.json")
    for item in provenance["files"]:
        require(sha(firmware / item["destination"]) == item["adapted_sha256"], "Adapted source differs from recorded build source: " + item["destination"])
        require(sha(evidence / "reference-source" / item["source"]) == item["upstream_sha256"], "Reference mapping mismatch")
    build_sources = load(evidence / "build-source-hashes.json")
    for name, digest in build_sources.items():
        require(sha(firmware / name) == digest, "Delivered source differs from built input: " + name)
    return {"status": "bounded_revision_sync_verified", "reference_originals_unchanged": 28, "baseline_locked_components_retained": 6,
            "changed_eda_nets": ["OUT_1", "OUT_3"], "output_gpios": [6, 5, 4, 7],
            "parts": 13, "nets": 10, "firmware_build": "passed", "firmware_bytes": len(image),
            "profile_flash_bytes": 4194304, "physical_flash_bytes": 16777216, "psram_enabled": False,
            "physical_runtime": "not_run", "pcb": "not_run"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.evidence), ensure_ascii=True))
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=True))
        sys.exit(1)
