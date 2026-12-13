"""Wokwi digital companion for a purchased kit and a JLCEDA LM75B expansion."""

import shutil
import tempfile
from pathlib import Path

from .devkit import RECIPE
from .devkit_firmware import (
    BUILD_FILES,
    HW_FILES,
    INPUTS,
    PCB_INPUTS,
    SOURCE,
    profile,
    report_file,
    verify_build,
    verify_hardware,
)
from .native_revision import check_files
from .production import dump, need, read_json, sha, write_json

MODEL = SOURCE.parent / "model"
MODEL_FILES = ("lm75b.chip.c", "lm75b.chip.json", "lm75b.chip.wasm", "test-model.cjs", "wokwi.toml")
PIN_NAMES = ("SDA", "SCL", "OS", "GND", "A2", "A1", "A0", "VCC")


def diagram(plan):
    """Use the verified J1 contacts and U1 straps. C1 is a separate physical check."""
    bus = plan["i2c"]
    harness = plan["purchased"]["harness"]
    supply, ground = "esp:3V3.1", "esp:GND.1"
    parts = [
        {
            "id": "esp",
            "type": "board-esp32-s3-devkitc-1",
            "top": 0,
            "left": 330,
            "attrs": {
                "flashSize": "16",
                "psramSize": "8",
                "psramType": "octal",
                "label": "DevKitC-1  /  N16R8",
            },
        },
        {"id": "U1", "type": "chip-lm75b", "top": 91, "left": 10, "attrs": {}},
        {
            "id": "R1",
            "type": "wokwi-resistor",
            "top": 42,
            "left": 128,
            "rotate": 90,
            "attrs": {"value": str(bus["pull_ohm"])},
        },
        {
            "id": "R2",
            "type": "wokwi-resistor",
            "top": 26,
            "left": 176,
            "rotate": 90,
            "attrs": {"value": str(bus["pull_ohm"])},
        },
    ]
    wires = [
        [supply, "U1:VCC", "red", ["v-52", "*", "v-108", "h28.8"]],
        ["U1:VCC", "R1:1", "red", ["h38.4", "*", "v-38.4"]],
        ["R1:1", "R2:1", "red", ["v-30", "*", "v-14"]],
        [ground, "U1:GND", "black", ["h-345", "v-96"]],
        ["U1:GND", "U1:A2", "black", ["v19.2", "h115.2"]],
        ["U1:A2", "U1:A1", "black", ["h19.2", "v-9.6"]],
        [
            "U1:A0",
            "U1:VCC" if "U1.7" in plan["nets"]["VDD33"] else "U1:A1",
            "red" if bus["address"] == 0x49 else "black",
            ["h19.2"],
        ],
    ]
    for key, ref, color, offset in (("2", "R1", "green", 38.4), ("3", "R2", "blue", 19.2)):
        row = harness[key]
        pin = "U1:" + row["net"]
        need("J1." + key in plan["nets"][row["net"]], "Unverified expansion harness")
        wires += [
            ["esp:" + str(row["gpio"]), ref + ":2", color, ["h-" + str(offset)]],
            [ref + ":2", pin, color, ["*", "h-25.6" if key == "2" else "h-44.8"]],
        ]
    wires.append(["esp:TX", "$serialMonitor:RX", "", []])
    return {
        "version": 1,
        "author": "JLCEDA LM75B daughterboard / digital checks",
        "editor": "wokwi",
        "parts": parts,
        "connections": wires,
    }


def description(data, plan):
    kit, bus = plan["purchased"], plan["i2c"]
    addr = f"0x{bus['address']:02X}"
    target = {
        "part": "esp",
        "type": "board-esp32-s3-devkitc-1",
        "hardware_model": kit["controller"],
        "revision": kit["revision"],
        "designator": None,
        "harness": kit["harness"],
        "limitations": "采购板为独立装配件。Wokwi 载体只执行数字部分，不能核实板卡版本、稳压器与布线。",
    }
    terminal = {"J1.1": "esp:3V3.1", "J1.2": "esp:8", "J1.3": "esp:9", "J1.4": "esp:GND.1"}
    terminal.update({"U1." + str(i): "U1:" + pin for i, pin in enumerate(PIN_NAMES, 1) if pin != "OS"})
    terminal.update({r + "." + n: r + ":" + n for r in ("R1", "R2") for n in ("1", "2")})
    mapping = [
        {
            "symbol": "I2C_" + v["net"],
            "eda_pin": "J1." + k,
            "eda_net": v["net"],
            "endpoint": terminal["J1." + k],
            "devkit_pin": v["devkit"],
            "peers": ["U1:" + v["net"]],
        }
        for k, v in kit["harness"].items()
        if "gpio" in v
    ]
    coverage = [
        ("kit", "native", [], ["esp"], target["limitations"]),
        (
            "socket",
            "behavioral_substitute",
            ["J1"],
            ["esp"],
            "四根虚拟连线代替线束及排针，不能测反插、压降、电容或接触。",
        ),
        (
            "sensor",
            "custom",
            ["U1"],
            ["U1"],
            "仅 Config/Temp 指针与读取、首读异常和测试故障。OS 空置；无阈值、模拟转换精度和热响应。",
        ),
        ("pull_sda", "native", ["R1"], ["R1"], "SDA 外部上拉 4.7 kΩ；需测实际上升沿。"),
        ("pull_scl", "native", ["R2"], ["R2"], "SCL 外部上拉 4.7 kΩ；需测高低电平宽度。"),
        ("bypass", "uncovered", ["C1"], [], "100 nF 去耦与实际供电瞬态需另验。"),
    ]
    cases = [
        (
            "target_pcb",
            "确认本版嘉立创扩展板",
            "在 project 下打开 hardware/project 的完整副本中的 .eprj3，选择 Schematic1 → P1 和 PCB2，对照 hardware/pcb-check/target-pcb.png。开发板 J1.1、12、15、22 依次接扩展板 J1.1、2、3、4。",
            f"J1.1→4 为 3V3 / SDA / SCL / GND；U1.7 接 {plan['pin_nets']['7']}，地址 {addr}；U1.3 留空。",
            ["kit", "socket", "sensor", "pull_sda", "pull_scl"],
        ),
        (
            "startup",
            "从本版镜像启动",
            "使用本包 wokwi.toml，或网页新建 S3 项目，重命名模板图后导入 diagram.json、lm75b.chip.c、lm75b.chip.json；编辑区按 F1 选 Upload Firmware and Start Simulation，加载 firmware-merged.bin。每次重启均重载该 BIN。",
            f"KIT_TEMP SDA=8 SCL=9 ADDR={addr} HZ=100000 PSRAM=8388608；先 PRIME DISCARD，再约每秒 TEMP 23.625 C。若看到 Hello 模板请停止重载。",
            ["kit", "sensor"],
        ),
        (
            "signed",
            "负温和边界",
            "点 U1，故障保持 0。温度滑块先拖到最左端，再到最右端，各保持至少 3 个模拟秒。",
            "依次稳定为 TEMP -55.000 C、TEMP 125.000 C；滑块步进为 0.125 °C。",
            ["sensor"],
        ),
        (
            "disconnect",
            "设备不应答及恢复",
            "将 U1 的故障滑块调至 1，等两个采样周期，再调回 0，保持 3 秒以上。",
            "失联期间 ERR IO 或 ERR TIMEOUT，不重复旧值；恢复后先 PRIME DISCARD 再显示当前温度。",
            ["kit", "sensor"],
        ),
        (
            "config",
            "配置异常",
            "将故障滑块调至 2，等两个周期，再回 0。",
            "ERR CONFIG，恢复后重新 PRIME DISCARD 再读数。",
            ["sensor"],
        ),
        (
            "range",
            "非法寄存器值",
            "先在正常状态读数，再将故障滑块调至 3，等两个周期，再回 0。",
            "注入 127 °C 的非法工作范围帧；ERR RANGE，恢复后先丢弃一次再读数。",
            ["sensor"],
        ),
    ]
    return {
        "simulation_version": "0.2",
        "project_id": data["project"]["id"],
        "revision": RECIPE + "-" + addr,
        "applicability": "interactive",
        "reason": "嘉立创温度扩展板与采购板的数字接口和固件联调",
        "target": target,
        "mappings": mapping,
        "auxiliary_mappings": [],
        "coverage": [dict(id=i, kind=k, designators=d, parts=p, limitations=l) for i, k, d, p, l in coverage],
        "models": [
            dict(
                id="lm75b",
                protocol="I2C",
                role="device",
                parts=["U1"],
                source="chip_source",
                binary="chip_binary",
                definition="chip_definition",
                contract="model_contract",
                independent_test="model_test",
            )
        ],
        "scenarios": [dict(id=i, title=t, steps=s, expected=e, coverage_ids=c) for i, t, s, e, c in cases],
        "pcb_test": {
            "report_file": "pcb_report",
            "source_files": {k: k for k in PCB_INPUTS},
            "terminal_map": terminal,
            "modeled_resistors": {"R1": 4700, "R2": 4700},
            "pin_reference": "schematic_netlist",
        },
    }


def resources(hw):
    roles = {
        "design.json": "design",
        "diagram.json": "diagram",
        "wokwi.toml": "wokwi_config",
        "lm75b.chip.c": "chip_source",
        "lm75b.chip.json": "chip_definition",
        "lm75b.chip.wasm": "chip_binary",
        "test-model.cjs": "model_test",
        "contract.md": "model_contract",
        "firmware-merged.bin": "firmware",
        "build-proof/build-environment.json": "firmware_build",
        "hardware/exports/netlist.enet": "schematic_netlist",
        "hardware/pcb-check/pcb-test-report.json": "pcb_report",
        **{"hardware/" + v: k for k, v in PCB_INPUTS.items()},
    }
    names = [
        entry.relative_to(hw / "project").as_posix() for entry in (hw / "project").rglob("*") if entry.is_file()
    ]
    manifests = [name for name in names if name.endswith(".eprj3")]
    need(len(manifests) == 1, "Expected exactly one expansion project")
    check_files(Path(manifests[0]), names)
    for name in sorted(names):
        path = "hardware/project/" + name
        if name.endswith(".eprj3"):
            roles[path] = "jlc_project"
        elif path not in roles:
            roles[path] = "native_" + str(len(roles))
    for name in [*HW_FILES, report_file(hw)]:
        path = "hardware/" + name
        roles.setdefault(path, "hardware_" + str(len(roles)))
    for name in BUILD_FILES:
        if name != "firmware-merged.bin":
            roles.setdefault("build-proof/" + name, "build_" + str(len(roles)))
    for name in (*INPUTS, "src/board_config.h"):
        roles["firmware-source/" + name] = "source_" + str(len(roles))
    return roles


def check_wires(drawing, binding, board):
    """Derive connected components from drawn wires independently of their routing."""
    net = {}
    for c in board["components"].values():
        ref = c["props"]["Designator"]
        if ref == "C1":
            continue  # Physical decoupling is deliberately not a digital model.
        for n, p in c["pinInfoMap"].items():
            if p["net"]:
                net[ref + "." + n] = p["net"]
    mapping = binding["terminal_map"]
    need(
        set(net) == set(mapping) and len(set(mapping.values())) == len(net),
        "Missing or duplicate virtual contact",
    )
    groups = {v: {v} for v in mapping.values()}
    serial = ("esp:TX", "$serialMonitor:RX")
    serial_count = 0
    for a, b, _, _ in drawing["connections"]:
        if (a, b) == serial:
            serial_count += 1
            continue
        need(a in groups and b in groups and a != b, "Wrong simulator terminal or unconnected OS")
        merged = groups[a] | groups[b]
        for n in merged:
            groups[n] = merged
    need(
        serial_count == 1
        and all(
            groups[mapping[k]] == {mapping[n] for n, v in net.items() if v == signal}
            for k, signal in net.items()
        ),
        "Simulator open or short against actual PCB nets",
    )


def inspect(candidate, design, paths, *, snapshot):
    """Only recorded files may be read, even when a session has unrelated neighbours."""
    rows = candidate["files"]
    need("diagram" in paths and len(rows) == len(paths), "Missing diagram or duplicate file identity")
    root = paths["diagram"].parent
    need(
        snapshot is None
        or root == (snapshot / "project").resolve()
        and all(r["path"] == "project/" + r["name"] for r in rows),
        "Wrong packaged expansion project path",
    )
    need(
        all(
            row["id"] == row["role"]
            and paths[row["id"]] == (root / row["name"]).resolve()
            and paths[row["id"]].is_relative_to(root)
            for row in rows
        ),
        "Wrong expansion snapshot layout",
    )
    hw = root / "hardware"
    roles = {row["name"]: row["id"] for row in rows}
    need(roles == resources(hw), "Incomplete JLCEDA expansion bundle")
    plan, sheet, board = verify_hardware(design, hw)
    need(
        dump({k: v for k, v in candidate.items() if k != "files"}) == dump(description(design, plan)),
        "Incorrect target, harness, coverage, model or acceptance scenarios",
    )
    drawing = read_json(paths["diagram"])
    check_wires(drawing, candidate["pcb_test"], board)
    need(dump(drawing) == dump(diagram(plan)), "Wrong LM75B diagram or address straps")
    for n in (*MODEL_FILES, "contract.md"):
        need(sha(root / n) == sha(MODEL / n), "Wrong reviewed chip artifact: " + n)
    from .simulation import _config

    config = _config(paths["wokwi_config"].read_text(encoding="utf-8"))
    need(
        config
        == {
            "wokwi": {
                "version": 1,
                "firmware": "firmware-merged.bin",
                "elf": "build-proof/compiled/firmware.elf",
            },
            "chips": [{"name": "lm75b", "binary": "lm75b.chip.wasm"}],
        },
        "Wokwi binary paths differ",
    )
    values = profile(design, sheet, board)
    verify_build(values, root / "firmware-source", root / "build-proof", merged=paths["firmware"])
    return paths


def prepare(spec_path, hardware, source, build, output):
    """Create an immutable session using the same CLI path as a subsequent feedback import."""
    from .simulation import prepare as snapshot

    hw, source, build = (Path(p).resolve(strict=True) for p in (hardware, source, build))
    spec_path = Path(spec_path).resolve(strict=True)
    data = read_json(spec_path)
    output = Path(output).resolve()
    need(
        not output.exists() and not any(output.is_relative_to(p) for p in (hw, source, build, MODEL, SOURCE)),
        "Choose a new directory outside the supplied sources",
    )
    plan, sheet, board = verify_hardware(data, hw, recalculate=True)
    values = profile(data, sheet, board)
    verify_build(values, source, build)
    roles = resources(hw)
    with tempfile.TemporaryDirectory(prefix="i2c-") as tmp:
        base = Path(tmp)
        write_json(base / "diagram.json", diagram(plan))
        candidate = description(data, plan)
        candidate["files"] = []
        for name, role in roles.items():
            dest = base / name
            if name != "diagram.json":
                if name.startswith("hardware/"):
                    src = hw / name.removeprefix("hardware/")
                elif name.startswith("firmware-source/"):
                    src = source / name.removeprefix("firmware-source/")
                elif name.startswith("build-proof/"):
                    src = build / name.removeprefix("build-proof/")
                elif name == "firmware-merged.bin":
                    src = build / name
                elif name == "design.json":
                    src = spec_path
                else:
                    src = MODEL / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
            candidate["files"].append(dict(id=role, role=role, name=name, path=name, sha256=sha(dest)))
        return snapshot(candidate, base, output)
