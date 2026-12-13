"""Verify the bounded four-output firmware against the shared S3 wiring and SDK."""
import argparse
import json
from pathlib import Path
import re
import sys

from .family import family_profile
from .interfaces import module_pin, resolved_bindings, s3_uart, verify_uart_export
from .spec import validate
from .production import read_json


def check(condition, message):
    if not condition:
        raise ValueError(message)


def logic_header(spec, *, model, reference, baseline=None, exported=None):
    check(validate(spec)["status"] == "spec_checks_passed", "Invalid shared contract")
    workflow = spec["workflow"]
    check(workflow["generate_firmware"] and spec["project"]["mode"] == "codesign", "Not a co-design contract")
    check(workflow["reference_source"] == reference and
          workflow["reference_modification"] == ("allowed" if reference else None), "Wrong reference permission")
    uart = s3_uart(spec, required=True)
    check(uart["model"] == model, "Wrong module")
    check(uart["baud"] == 115200, "Case requires UART 115200, review protocol and test instrument")
    facts = {row["id"]: row["value"] for row in spec["facts"]}
    actual_parts = {part["id"]: facts[part["model_fact"]] for part in spec["components"]}
    check(actual_parts == {"controller": model, "output_header": "PZ254V-11-04P_C492403",
                           **{f"pulldown_{i}": "0603WAF1002T5E_C25804" for i in range(1, 5)}},
          "Device selection differs from reviewed case")
    bindings = resolved_bindings(spec)
    check(set(bindings) == {"OUTPUT_" + str(i) for i in range(1, 5)}, "Four output bindings required")
    outputs = []
    for i in range(1, 5):
        row = bindings[f"OUTPUT_{i}"]
        contact = {"component": "output_header", "pin": str(i), "direction": "passive", "kind": "signal"}
        check(row["component"] == "controller" and row["net"] == f"out_{i}" and
              row["direction"] == "output" and contact in row["contacts"], "Output contact changed")
        match = re.fullmatch(r"GPIO(\d+)", row["physical_pin"])
        check(match is not None, "Wrong bound GPIO")
        outputs.append(int(match[1]))
    if baseline is None:
        check(outputs == [4, 5, 6, 7], "Case hardware GPIO allocation changed; review all artifacts")
    else:
        from .native_revision import revision_plans, verify_export
        check(exported is not None, "A revision requires the actual JLCEDA schematic export")
        _, revised, _ = revision_plans(baseline, spec)
        verify_export(exported, revised)
        check(sorted(outputs) == [4, 5, 6, 7], "Unexpected revised GPIO set")
    if exported is not None:
        verify_logic_export(exported, outputs, uart)
    header = "/* Generated from ../design.json by sync_contract.py; checked before release. */\n#ifndef BOARD_CONFIG_H\n#define BOARD_CONFIG_H\n"
    for i, gpio in enumerate(outputs, 1):
        header += f"#define BOARD_OUTPUT_{i}_GPIO {gpio}\n"
    for signal in uart["signals"]:
        header += f"#define BOARD_{signal['gpio_fact'].upper()} {signal['gpio']}\n"
    header += f"#define BOARD_UART_BAUD {uart['baud']}\n#endif\n"
    timeout = next(f for f in spec["facts"] if f["id"] == "timeout_ms")
    check(timeout["value"] == 5000 and timeout["status"] == "confirmed", "Timeout policy changed")
    return header, outputs, uart


def verify_logic_export(exported, outputs, uart):
    verify_uart_export(uart, exported)
    nets = {}
    components = list(exported["components"].values())
    for component in components:
        name = component["props"]["Designator"]
        for pin in component["pinInfoMap"].values():
            if pin["net"]:
                nets.setdefault(pin["net"], set()).add(name + "." + pin["number"])
    check(len(components) == 13 and len(nets) == 10, "Unexpected hardware topology")
    parts = {c["props"]["Designator"]: c for c in components}
    family = family_profile(uart["model"])
    reviewed = {"ESP32-S3-WROOM-1-N8R8": "C2913201", "ESP32-S3-WROOM-1-N16R8": "C2913202"}
    check(parts["U1"]["props"]["Supplier Part"] == reviewed[uart["model"]], "Wrong controller C number")
    for ref, part in parts.items():
        if ref.startswith(("J", "R")):
            props = part["props"]
            expected = ("PZ254V-11-04P", "C492403") if ref.startswith("J") else ("0603WAF1002T5E", "C25804")
            check((props["Manufacturer Part"], props["Supplier Part"]) == expected, "Wrong part: " + ref)
    for i, gpio in enumerate(outputs, 1):
        alias = f"IO{gpio}"
        number = module_pin(family, alias)
        check([p["name"] for p in parts["U1"]["pinInfoMap"].values() if p["number"] == number] == [alias],
              "Wrong module pin alias: " + alias)
        check(nets.get(f"OUT_{i}") == {f"U1.{number}", f"J2.{i}", f"R{i + 2}.1"}, "Output mismatch")
        check(f"R{i + 2}.2" in nets["GND"], "Missing pulldown ground")


def sync_logic(firmware, *, model, reference, flash_mb):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--hardware-output", type=Path)
    parser.add_argument("--baseline", type=Path, help="Compare original co-design with the actual revised JLCEDA export")
    parser.add_argument("--sdkconfig", type=Path)
    args = parser.parse_args()
    try:
        spec = read_json(firmware.parent / "design.json")
        exported = read_json(args.hardware_output / "exports/netlist.enet") if args.hardware_output else None
        baseline = read_json(args.baseline) if args.baseline else None
        check(not args.baseline or isinstance(baseline, dict), "Invalid revision baseline")
        text, outputs, uart = logic_header(spec, model=model, reference=reference,
                                          baseline=baseline, exported=exported)
        path = firmware / "src/board_config.h"
        check("#define LOGIC_TIMEOUT_MS UINT64_C(5000)" in (firmware / "src/logic_control.h").read_text(encoding="utf-8"),
              "Core timeout differs from contract")
        if args.sdkconfig:
            config = dict(line.split("=", 1) for line in args.sdkconfig.read_text(encoding="utf-8").splitlines()
                          if line and not line.startswith("#") and "=" in line)
            expected = {"CONFIG_IDF_TARGET": '"esp32s3"', f"CONFIG_ESPTOOLPY_FLASHSIZE_{flash_mb}MB": "y",
                        "CONFIG_ESPTOOLPY_FLASHMODE_QIO": "y", "CONFIG_SPIRAM": "y", "CONFIG_SPIRAM_MODE_OCT": "y",
                        "CONFIG_SPIRAM_SPEED_80M": "y", "CONFIG_SPIRAM_BOOT_INIT": "y", "CONFIG_ESP_CONSOLE_NONE": "y"}
            for name, value in expected.items():
                check(config.get(name) == value, "Actual SDK configuration mismatch: " + name)
        if args.write:
            path.write_text(text, encoding="utf-8")
        check(path.read_text(encoding="utf-8") == text, "board_config.h does not match shared contract")
        print(json.dumps({"status": "passed", "outputs": outputs, "timeout_ms": 5000, "uart": uart,
                          "hardware_export_checked": args.hardware_output is not None,
                          "actual_sdkconfig_checked": args.sdkconfig is not None}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        print("Interface sync blocked: " + str(error), file=sys.stderr)
        return 1
