"""Entry points for spec checks, planning, and real schematic generation."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

from .spec import design_contract, validate


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def read_spec(path):
    raw = path.read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Specification exceeds the 2 MB input limit")

    def nonfinite(value):
        raise ValueError("Non-finite JSON number: " + value)

    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object,
                      parse_constant=nonfinite), hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_outputs(output, data, report):
    # Never overwrite a previous report or partially replace design artifacts.
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "report.json", report)
    lines = ["# 设计规格检查", "", "状态：`" + report["status"] + "`", "",
             "仅检查声明的一致性；尚未生成 EDA 工程或固件，也未执行硬件验证。", ""]
    for finding in report["findings"]:
        lines.extend([f"- [{finding['severity']}] {finding['code']} `{finding['path']}`",
                      "  " + finding["message"].replace("\n", " "),
                      "  处理：" + finding["action"].replace("\n", " ")])
    if not report["findings"]:
        lines.append("声明范围内的规格检查通过。器件支持与工程生成仍需后续适配器验证。")
    lines.extend(["", "## 检查范围与限制", ""] + ["- " + text for text in report["limits"]])
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if report["status"] != "spec_checks_passed":
        return
    write_json(output / "design-contract.json", design_contract(data))
    pins = {pin["id"]: pin for pin in data["pins"]}
    bindings = data["firmware"]["bindings"] if data["firmware"] else []

    def cell(value):
        value = str(value)
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r")) else value

    with (output / "interfaces.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["net", "net_kind", "component", "pin_id", "pin_name", "direction", "firmware_symbols"])
        for net in data["nets"]:
            for pin_id in net["pins"]:
                pin = pins[pin_id]
                symbols = [binding["symbol"] for binding in bindings
                           if binding["net"] == net["id"] and binding["controller_pin"] == pin_id]
                writer.writerow(map(cell, [net["id"], net["kind"], pin["component"], pin_id, pin["name"],
                                           pin["direction"], ";".join(symbols)]))


def main(argv=None):
    parser = argparse.ArgumentParser(description="ESP32-S3 规格检查、受限原理图规划与 EDA 生成（尚未接入模型）")
    commands = parser.add_subparsers(dest="command", required=True)
    checker = commands.add_parser("validate", help="检查结构、来源引用、连接与声明预算")
    checker.add_argument("spec", type=Path)
    checker.add_argument("--output", type=Path, help="输出到一个尚不存在的目录")
    planner = commands.add_parser("plan", help="检查真实器件支持范围并输出受限原理图规划（不启动 EDA）")
    planner.add_argument("spec", type=Path)
    planner.add_argument("--output", type=Path, required=True)
    generator = commands.add_parser("generate", help="通过本机 EDA CLI 创建、回读并验证原理图")
    generator.add_argument("spec", type=Path)
    generator.add_argument("--cli", type=Path, required=True)
    generator.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        data, digest = read_spec(args.spec)
        if args.command == "plan":
            from .planner import build_plan
            plan = build_plan(data)
            args.output.mkdir(parents=True,exist_ok=False)
            write_json(args.output/"plan.json",plan)
            print(json.dumps({"status":"plan_ready","recipe":plan["recipe"],"parts":len(plan["parts"]),"eda":"not_run"},ensure_ascii=False))
            return 0
        if args.command == "generate":
            from .eda_runner import EdaError, generate
            try:
                report = generate(data,args.cli,args.output)
            except EdaError as error:
                print("EDA 生成失败："+str(error),file=sys.stderr)
                return 2
            print(json.dumps(report,ensure_ascii=False,indent=2))
            return 0
        report = validate(data)
        report["input_sha256"] = digest
        if args.output is not None:
            write_outputs(args.output, data, report)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return {"spec_checks_passed": 0, "blocked": 1, "invalid": 2}[report["status"]]
    except (OSError, ValueError, RecursionError) as error:
        print("规格检查失败：" + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
