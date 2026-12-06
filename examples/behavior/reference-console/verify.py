"""Check this frozen UART-reference case; not a general C/Kconfig analyzer."""
import argparse
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reference_guard(evidence):
    manifest = load(evidence / "source-manifest.json")
    before = load(evidence / "reference-before.json")
    base = evidence / "source"
    actual = {}
    for item in manifest["files"]:
        relative = PurePosixPath(item["path"])
        require(not relative.is_absolute() and ".." not in relative.parts, "Unsafe reference path")
        path = base / relative
        require(path.resolve().is_relative_to(base.resolve()), "Reference path escaped snapshot")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest == item["sha256"], "Reference source changed: " + item["path"])
        actual[item["path"]] = digest
    files = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}
    require(files == set(actual) and actual == before, "Reference snapshot files/baseline changed")
    return manifest, actual


def canonical(nets):
    return {name: sorted(ends) for name, ends in nets.items()}


def verify(evidence, case=None, profile=None):
    case = case or Path(__file__).resolve().parent
    expected = load(case / "acceptance.json")
    spec = load(case / "hardware.json")
    analysis = load(case / "reference-analysis.json")
    manifest, actual = reference_guard(evidence)
    require(manifest["commit"] == analysis["commit"] == expected["reference_commit"], "Reference commit mismatch")
    require(len(actual) == expected["reference_files"], "Incomplete reference snapshot")
    profile = profile if profile is not None else analysis["profile"]
    require(profile["target"] == "esp32s3" and profile["transport"] == "uart_default", "Unsupported reference transport/target; hardware adaptation required")
    require(profile["uart"] == {"channel": 0, "tx_gpio": 43, "rx_gpio": 44, "baud": 115200,
                                "data_bits": 8, "parity": "none", "stop_bits": 1, "flow_control": "none"},
            "Reference UART profile does not match fixed hardware")
    require(profile["secondary_console"] == "none" and profile["declared_flash_bytes"] == 4194304,
            "Profile differs from the analyzed upstream defaults")
    require(analysis["provenance"]["reference_build"] == "not_run", "A reference build was not performed in this case")
    require(spec["project"]["mode"] == "hardware_only" and spec["firmware"] is None, "Hardware-only delivery changed")
    workflow = spec["workflow"]
    require(workflow["generate_firmware"] is False and workflow["reference_source"] == "reference_console"
            and workflow["reference_modification"] == "forbidden", "Independent reference/output/permission choices changed")
    facts = {f["id"]: f["value"] for f in spec["facts"]}
    require(facts["uart_tx_gpio"] == profile["uart"]["tx_gpio"] and facts["uart_rx_gpio"] == profile["uart"]["rx_gpio"]
            and facts["uart_baud"] == profile["uart"]["baud"], "Shared UART facts differ from reference profile")
    require(expected["reference_commit"] in next(s["description"] for s in spec["sources"] if s["id"] == "reference_console"),
            "Reference version was lost from shared source record")

    generated = evidence / expected.get("generated_directory", "generated")
    require(generated.resolve().is_relative_to(evidence.resolve()), "Generated artifact path escaped case")
    report = load(generated / "generation-report.json")
    plan = load(generated / "resolved-plan.json")
    contract = load(evidence / "validation/design-contract.json")
    require(report["status"] == "schematic_verified" and report["part_count"] == 13, "New schematic did not pass")
    require(contract["workflow"] == workflow == plan["contract"]["workflow"], "Reference/permission choices lost in tooling")
    require(contract["firmware"] is None and plan["contract"]["firmware"] is None, "Unexpected firmware contract")
    require(load(generated / "input.json") == spec, "Generated hardware input differs from case")
    for key in ("library_identity", "runtime_match", "eda", "schematic_drc", "reopen"):
        require(report["checks"][key] == "passed", "Hardware check missing: " + key)
    for key in ("firmware_build", "hardware_test", "pcb"):
        require(report["checks"][key] == "not_run", "Unexecuted check was claimed: " + key)
    require(report["session_cleanup"] == "passed", "Owned generation sessions not closed")
    require(canonical(report["actual_nets"]) == canonical(expected["nets"]), "Report nets differ from acceptance")
    exported = load(generated / "exports/netlist.enet")
    nets = {}
    components = list(exported["components"].values())
    for component in components:
        name = component["props"]["Designator"]
        for pin in component["pinInfoMap"].values():
            if pin["net"]:
                nets.setdefault(pin["net"], []).append(name + "." + pin["number"])
    require(canonical(nets) == canonical(expected["nets"]) and len(components) == 13, "Exported wiring differs from acceptance")
    require(nets["UART_TX"] == ["U1.37", "J3.3"] and nets["UART_RX"] == ["U1.36", "J3.4"], "UART header wiring mismatch")
    module = next(c for c in components if c["props"]["Designator"] == "U1")
    require(module["props"]["Manufacturer Part"] == expected["model"], "Wrong exact module")
    capacity = load(generated / "module-configuration.json")
    require(capacity["flash_kib"] * 1024 >= profile["declared_flash_bytes"], "Physical module catalog capacity below reference profile")
    require(max(p["offset"] + p["size"] for p in analysis["partitions"]) <= profile["declared_flash_bytes"], "Reference partition range exceeds declared Flash")
    with (generated / "exports/bom.csv").open(encoding="utf-16", newline="") as handle:
        bom = list(csv.DictReader(handle, delimiter="\t"))
    require(sum(int(row["Quantity"]) for row in bom) == 13, "BOM quantity mismatch")
    readbacks = list((generated / "evidence").glob("*-verify-reopened.json"))
    require(len(readbacks) == 1, "Missing actual reopen response")
    reopened = load(readbacks[0])
    require(reopened["ok"] is True and reopened["value"]["passed"] is True and reopened["value"]["drc"] == [], "Reopen did not pass")
    require(canonical(reopened["value"]["actualNets"]) == canonical(expected["nets"]), "Reopened wiring mismatch")
    require(not any(p.suffix.lower() in (".bin", ".elf") for p in evidence.rglob("*") if p.is_file()), "Unexpected firmware binary in hardware-only case")
    return {"status": "static_uart_profile_matches_checked_hardware", "source_files_unchanged": len(actual),
            "parts": 13, "nets": len(nets), "profile_resolution": "host static analysis; no Kconfig/build execution",
            "firmware_generation": "not_requested", "firmware_build": "not_run", "hardware_test": "not_run"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.evidence)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=True))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=True))
