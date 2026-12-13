"""Sync this case's pin header only after the supplied baseline locks pass."""
import argparse
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from codesign_agent.changes import compare_specs
from codesign_agent.interfaces import s3_uart


def expected_header(baseline, spec):
    report = compare_specs(baseline, spec)
    if report["status"] == "blocked":
        raise ValueError("Baseline gate blocked interface sync: " + ",".join(f["code"] for f in report["findings"]))
    pins = {p["id"]: p for p in spec["pins"]}
    uart = s3_uart(spec, required=True)
    text = "/* Generated from design.json interface bindings. SPDX-License-Identifier: CC0-1.0 */\n#ifndef BOARD_CONFIG_H\n#define BOARD_CONFIG_H\n"
    for binding in sorted(spec["interface_bindings"], key=lambda b: b["symbol"]):
        name = pins[binding["controller_pin"]]["name"]
        match = re.fullmatch(r"GPIO(\d+)", name)
        if not match:
            raise ValueError("Case supports explicit GPIO bindings only")
        text += f"#define BOARD_{binding['symbol']}_GPIO {int(match[1])}\n"
    for signal in uart["signals"]:
        text += f"#define BOARD_{signal['gpio_fact'].upper()} {signal['gpio']}\n"
    text += f"#define BOARD_UART_BAUD {uart['baud']}\n"
    return text + "#endif\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    case = Path(__file__).resolve().parent
    try:
        baseline = json.loads((args.baseline or case / "baseline.json").read_text(encoding="utf-8"))
        spec = json.loads((case / "design.json").read_text(encoding="utf-8"))
        text = expected_header(baseline, spec)
        target = case / "firmware/src/board_config.h"
        if args.write:
            target.write_text(text, encoding="utf-8")
        if target.read_text(encoding="utf-8") != text:
            raise ValueError("Stale firmware pin header; shared revision has not been synchronized")
        print(json.dumps({"status": "passed", "header_written": args.write, "baseline_locks": "passed"}))
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}))
        sys.exit(1)
