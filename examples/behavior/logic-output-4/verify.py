"""Offline artifact checks for this bounded case; does not run EDA or prove hardware."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(nets):
    return {name: sorted(endpoints) for name, endpoints in nets.items()}


def verify(artifacts):
    case = Path(__file__).resolve().parent
    expected = load(case / "acceptance.json")
    spec = load(case / "design.json")
    generated = artifacts / "generated"
    report = load(generated / "generation-report.json")
    contract = load(artifacts / "validation/design-contract.json")
    require(load(generated / "input.json") == spec, "Generated input differs from case design")
    require(hashlib.sha256((generated / "input.json").read_bytes()).hexdigest() == report["input_sha256"],
            "Generation input hash mismatch")
    require(report["status"] == "schematic_verified", "Generation did not pass")
    for name in ("spec_consistency", "library_identity", "runtime_match", "eda", "schematic_drc", "reopen"):
        require(report["checks"][name] == "passed", "Missing pass: " + name)
    require(report["session_cleanup"] == "passed", "Owned sessions not cleaned up")
    require(report["module_match"]["model"] == expected["model"], "Wrong module model")
    require(report["part_count"] == expected["part_count"], "Wrong part count")
    require(canonical(report["actual_nets"]) == canonical(expected["nets"]), "Report nets differ from acceptance")
    require(len(report["actual_nets"]) == expected["net_count"], "Wrong net count")
    require(all(report["format_summary"][key] == value for key, value in expected["format_expected"].items()),
            "Format diagnostics changed; inspect actual output")
    for name in ("pcb", "firmware_build", "hardware_test"):
        require(report["checks"][name] == "not_run", "Unrequested check was presented as executed: " + name)
    require(contract["workflow"] == spec["workflow"], "Workflow choices were lost")
    require(contract["firmware"] is None and contract["contract_version"] == "0.2", "Wrong contract version/output")
    require(contract["interface_bindings"] == spec["interface_bindings"], "Shared bindings were lost")

    exported = load(generated / "exports/netlist.enet")
    components = exported["components"]
    require(len(components) == expected["part_count"], "Exported component count mismatch")
    nets = {}
    identities = {}
    for component in components.values():
        name = component["props"]["Designator"]
        require(name not in identities, "Duplicate exported designator")
        identities[name] = component["props"]
        for pin in component["pinInfoMap"].values():
            if pin["net"]:
                nets.setdefault(pin["net"], []).append(name + "." + pin["number"])
    require(canonical(nets) == canonical(expected["nets"]), "Exported netlist differs from acceptance")
    require(identities["U1"]["Manufacturer Part"] == expected["model"], "Exported module identity mismatch")
    require(identities["U1"]["Supplier Part"] == report["module_match"]["lcsc_id"], "Supplier identity mismatch")

    bom_path = generated / "exports/bom.csv"
    # The tested editor exports TSV with a UTF-16 BOM; preserve original bytes.
    bom_encoding = "utf-16" if bom_path.read_bytes()[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    with bom_path.open(encoding=bom_encoding, newline="") as handle:
        bom = list(csv.DictReader(handle, delimiter="\t"))
    require(sum(int(row["Quantity"]) for row in bom) == expected["part_count"], "BOM quantity mismatch")
    module_rows = [row for row in bom if row["Designator"] == "U1"]
    require(len(module_rows) == 1 and module_rows[0]["Manufacturer Part"] == expected["model"], "BOM model mismatch")
    with (artifacts / "validation/interfaces.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    symbols = {row["interface_symbols"]: row["net"] for row in rows if row["interface_symbols"]}
    require(symbols == expected["output_symbols"], "Interface CSV symbols mismatch")
    require(len(rows) == 8, "Expected two endpoints per channel in interface CSV")

    readbacks = list((generated / "evidence").glob("*-verify-reopened.json"))
    require(len(readbacks) == 1, "Expected one actual reopened-project response")
    readback = load(readbacks[0])
    require(readback["ok"] is True and readback["value"]["passed"] is True, "Reopened response did not pass")
    require(readback["value"]["drc"] == [], "Reopened DRC is not empty")
    require(canonical(readback["value"]["actualNets"]) == canonical(expected["nets"]), "Reopened nets mismatch")
    require((generated / "exports/schematic.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), "Missing PNG export")
    require(len(list((generated / "project").glob("*.eprj3"))) == 1, "Missing folder-project manifest")
    return {"status": "passed", "scope": "offline artifacts against prewritten case acceptance; no EDA/build/physical execution",
            "model": expected["model"], "parts": len(components), "nets": len(nets), "channels": 4}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.artifacts)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=True))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=True))
