"""Generate/check board pin constants and cross-check real EDA/SDK artifacts."""
import argparse
import json
from pathlib import Path
import re


def check(condition, message):
    if not condition:
        raise ValueError(message)


def expected_header(spec):
    facts = {f["id"]: f["value"] for f in spec["facts"]}
    pins = {p["id"]: p for p in spec["pins"]}
    check(spec["workflow"]["generate_firmware"] is True and spec["project"]["mode"] == "codesign", "Not a co-design contract")
    check(spec["workflow"]["reference_source"] == "logic4_reference" and spec["workflow"]["reference_modification"] == "allowed", "Wrong mixed reference permission")
    bindings = {b["symbol"]: b for b in spec["interface_bindings"]}
    check(set(bindings) == {"OUTPUT_" + str(i) for i in range(1, 5)}, "Four output bindings required")
    output = []
    for i in range(1, 5):
        pin = pins[bindings["OUTPUT_" + str(i)]["controller_pin"]]
        match = re.fullmatch(r"GPIO(\d+)", pin["name"])
        check(match is not None and pin["component"] == "controller", "Wrong bound GPIO")
        output.append(int(match[1]))
    check(output == [4, 5, 6, 7], "Case hardware GPIO allocation changed; review all artifacts")
    header = "/* Generated from ../design.json by sync_contract.py; checked before release. */\n#ifndef BOARD_CONFIG_H\n#define BOARD_CONFIG_H\n"
    for i, gpio in enumerate(output, 1):
        header += f"#define BOARD_OUTPUT_{i}_GPIO {gpio}\n"
    header += (f"#define BOARD_UART_TX_GPIO {facts['uart_tx_gpio']}\n"
               f"#define BOARD_UART_RX_GPIO {facts['uart_rx_gpio']}\n"
               f"#define BOARD_UART_BAUD {facts['uart_baud']}\n#endif\n")
    check(facts["timeout_ms"] == 5000, "Timeout policy changed")
    return header, output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--hardware-output", type=Path)
    parser.add_argument("--sdkconfig", type=Path)
    args = parser.parse_args()
    firmware = Path(__file__).resolve().parent
    spec = json.loads((firmware.parent / "design.json").read_text(encoding="utf-8"))
    text, outputs = expected_header(spec)
    path = firmware / "src/board_config.h"
    if args.write:
        path.write_text(text, encoding="utf-8")
    check(path.read_text(encoding="utf-8") == text, "board_config.h does not match shared contract")
    check("#define LOGIC_TIMEOUT_MS UINT64_C(5000)" in (firmware / "src/logic_control.h").read_text(encoding="utf-8"), "Core timeout differs from contract")
    if args.hardware_output:
        exported = json.loads((args.hardware_output / "exports/netlist.enet").read_text(encoding="utf-8-sig"))
        nets = {}
        components = list(exported["components"].values())
        for component in components:
            name = component["props"]["Designator"]
            for pin in component["pinInfoMap"].values():
                if pin["net"]:
                    nets.setdefault(pin["net"], set()).add(name + "." + pin["number"])
        check(len(components) == 13 and len(nets) == 10, "Unexpected hardware topology")
        for i, gpio in enumerate(outputs, 1):
            check(nets["OUT_" + str(i)] == {f"U1.{gpio}", f"J2.{i}", f"R{i + 2}.1"}, "Output mismatch")
            check(f"R{i + 2}.2" in nets["GND"], "Missing pulldown ground")
        check(nets["UART_TX"] == {"U1.37", "J3.3"} and nets["UART_RX"] == {"U1.36", "J3.4"}, "UART net mismatch")
        module = next(c for c in components if c["props"]["Designator"] == "U1")
        check(module["props"]["Manufacturer Part"] == "ESP32-S3-WROOM-1-N8R8", "Wrong module")
    if args.sdkconfig:
        config = dict(line.split("=", 1) for line in args.sdkconfig.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#") and "=" in line)
        expected = {"CONFIG_IDF_TARGET": '"esp32s3"', "CONFIG_ESPTOOLPY_FLASHSIZE_8MB": "y",
                    "CONFIG_ESPTOOLPY_FLASHMODE_QIO": "y", "CONFIG_SPIRAM": "y", "CONFIG_SPIRAM_MODE_OCT": "y",
                    "CONFIG_SPIRAM_SPEED_80M": "y", "CONFIG_SPIRAM_BOOT_INIT": "y", "CONFIG_ESP_CONSOLE_NONE": "y"}
        for name, value in expected.items():
            check(config.get(name) == value, "Actual SDK configuration mismatch: " + name)
    print(json.dumps({"status": "passed", "outputs": outputs, "timeout_ms": 5000,
                      "hardware_export_checked": args.hardware_output is not None,
                      "actual_sdkconfig_checked": args.sdkconfig is not None}))
