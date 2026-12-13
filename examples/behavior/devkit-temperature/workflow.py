"""Create the optional horizontal view from the two actual board revisions."""

import argparse
import sys
from pathlib import Path

CASE = Path(__file__).resolve().parent
ROOT = CASE.parents[2]
sys.path.insert(0, str(ROOT))
from codesign_agent.devkit_firmware import (
    PCB_INPUTS,
    profile,
    verify_build,
    verify_hardware,
)
from codesign_agent.production import check, need, read_json, sha
from codesign_agent.simulation import check as simulation
from codesign_agent.workflow import STAGES, Store, prepare

ARC = ROOT / "artifacts/behavior/2026-12-13-devkit-temperature"


def proof(path, description, kind="tool_execution"):
    return dict(path=str(path.resolve()), description=description, sha256=sha(path), kind=kind)


def design(path, description):
    return proof(path, description, "design_record")


def phase(stage, rev, arc):
    hw = arc / stage
    app = arc / ("app" + rev)
    source = app / "firmware"
    build = app / "build-proof"
    initial = stage == "initial"
    spec_path = CASE / ("initial.json" if initial else "design.json")
    data = read_json(spec_path)
    plan, sheet, board = verify_hardware(data, hw)
    values = profile(data, sheet, board)
    verify_build(values, source, build)
    need(values[2] == int(rev, 16), "Wrong revision address")
    release = arc / "manufacturing" / ("baseline" if initial else "review")
    mfg = check(read_json(release / "review.json"), release)
    need(
        mfg == read_json(release / "production-report.json") and mfg["status"] == "blocked",
        "Unexpected engineering review",
    )
    log = hw / ("board-report.json" if initial else "revision-report.json")
    spec = design(spec_path, "共享规格 · 地址 0x" + rev)
    details = [spec]
    if not initial:
        details.append(proof(hw / "change-report.json", "改版当时的需求差异与锁定检查"))
    pcb = [
        proof(hw / "pcb-check/target-pcb.png", "目标板铜层与排针"),
        proof(hw / "pcb-check/pcb-test-report.json", "嘉立创原生 PCB 与 CAM 检查"),
    ]
    names = dict(
        pcb_native="PCB2 原生文件",
        pcb_readback="编辑器重开回读",
        pcb_netlist="PCB 实际网表",
        fabrication="制造几何检查集",
        gerber="嘉立创原始 Gerber",
    )
    pcb.extend(proof(hw / path, names[key]) for key, path in PCB_INPUTS.items())
    if not initial:
        pcb.append(proof(arc / "manufacturing/cam-delta.json", "两个地址版本的铜层差异"))
    return plan, {
        "requirements": (
            "completed",
            "板端 3.2～3.4 V，1 Hz 输出。"
            + ("初版 0x48。" if initial else "系统预留 0x48，改用 0x49，排针顺序保持。"),
            [],
            details,
        ),
        "solution": (
            "completed",
            "复用成品开发板，单独设计短线温度探头。扩展板仅用 3V3，100 kHz 开漏总线。",
            [],
            [spec, design(hw / "plan.json", "采购型号、线束与上拉预算")],
        ),
        "circuit": (
            "completed",
            "嘉立创 EDA 原生原理图，5 件 4 组。U1.7 接 " + plan["pin_nets"]["7"] + "，U1.3 留空。",
            [],
            [
                design(hw / "exports/schematic.png", "Schematic1 → P1"),
                proof(log, "原生生成或改版记录"),
                design(hw / "exports/bom-utf8.tsv", "嘉立创 BOM 可读副本"),
            ],
        ),
        "firmware": (
            "completed",
            "ESP-IDF 5.4 真实构建，已回读 ELF 与 BIN：GPIO8 / GPIO9，0x" + rev + "，100 kHz。",
            [],
            [
                proof(build / "firmware-merged.bin", "0x" + rev + " 合并镜像", "firmware_image"),
                proof(build / "compiled/firmware.elf", "目标 ELF"),
                proof(build / "merge-map.json", "链接地址和镜像身份"),
                proof(app / "target-build.txt", "编译日志"),
            ],
        ),
        "pcb": (
            "completed",
            "PCB2 原生两层板，J1 锁定，4 网 / 17 个有网焊盘 / 11 孔。"
            + ("初版保存、重开与铜连接检查通过。" if initial else "更换一段铜线，保留其余 27 段。"),
            [],
            pcb,
        ),
        "manufacturing": (
            "blocked",
            "嘉立创单板工程审核提案：4 SMD、1 THT。未提交工厂。",
            ["钢网与丝印、孔与工艺、拼板、料号和贴装方向待核。", "缺少当版审核和生产定稿。"],
            [
                proof(release / "production-report.json", "9 项未放行原因"),
                design(release / "production-report.md", "审核问题单"),
            ],
        ),
    }


def make(output, arc=ARC):
    ready = CASE / "ready"
    report = simulation(read_json(ready / "session.json"), ready)
    need(
        report == read_json(ready / "simulation-report.json")
        and report["agent"] == "not_run"
        and report["user"] == "pending",
        "Expected unobserved, checked target snapshot",
    )
    old, rows = phase("initial", "48", arc)
    new, updates = phase("revision", "49", arc)
    kit = old["purchased"]
    need(kit == new["purchased"], "Purchased kit changed")
    rows.update(
        inventory=(
            "completed",
            "锁定开发板、LM75BD,118 和四针排针。宿主基准，不代表用户实物库存。",
            [],
            [
                design(CASE / "request.md", "设计任务与采购边界"),
                design(arc / "sources.json", "板卡与器件资料来源"),
            ],
        ),
        agent_test=("pending", "初版无 Wokwi 运行证据。", [], []),
        user_test=("pending", "没有初版用户反馈。", [], []),
        physical=("pending", "初版没有实物记录。", [], []),
        delivery=("blocked", "仅有工程样稿。", ["尚无生产定稿和实板验证。"], []),
    )

    def stage(key, entries):
        status, note, blockers, evidence = entries[key]
        return dict(id=key, status=status, note=note, blockers=blockers, evidence=evidence)

    state = dict(
        workflow_version="0.2",
        project=dict(id="kit_temp", title="温度探头 · 开发板与嘉立创扩展板"),
        delivery=dict(
            form="development_board",
            custom_pcb=True,
            test_scope="target_pcb",
            rationale="复用成品板和 USB 串口，用独立的嘉立创温度扩展板隔开热源。",
            purchased=[
                dict(
                    id="controller",
                    model=kit["controller"],
                    revision=kit["revision"],
                    locked=True,
                    source="乐鑫 DevKitC-1 v1.1 使用指南和订购表，见资料来源。",
                    note="J1.1 / 12 / 15 / 22，100 mm 四线。成品板不是探头贴片 BOM 中的模组。",
                )
            ],
        ),
        firmware=dict(generate=True, reference=False, modification="not_applicable", runnable=True),
        stages=[stage(key, rows) for key, _, _ in STAGES],
    )
    prepare(state, ROOT, output)
    store = Store(output)
    change = store.change(
        dict(
            base_revision=1,
            stage="requirements",
            areas=["requirements", "pins"],
            configuration=None,
            note="系统预留 0x48：把 U1.7 从 GND 改接 VDD33，使用 0x49。保留 J1 和采购板。",
        )
    )
    need(
        {"pcb", "firmware", "agent_test", "user_test", "manufacturing", "physical"}
        <= set(change["event"]["affected"]),
        "Incomplete revision invalidation",
    )
    checks = arc / "checks"
    updates.update(
        agent_test=(
            "blocked",
            "主机驱动、独立芯片模型、四种配对和接线检查通过。Wokwi 尚无本版运行记录。",
            ["未确认合并镜像启动及六个场景的实际结果。"],
            [
                proof(checks / "model.json", "芯片 WASM 独立检查"),
                proof(checks / "pair.json", "两个地址的交叉配对"),
                proof(checks / "host-run.stdout.txt", "65,536 帧主机测试"),
                proof(checks / "wokwi-lint.json", "官方离线接线检查"),
                proof(ready / "simulation-report.json", "目标板与固件绑定状态"),
                design(checks / "web-attempt.md", "网页运行限制"),
            ],
        ),
        user_test=(
            "pending",
            "待完成本版运行，再由用户操作六个场景并反馈。",
            ["缺少用户实际反馈。"],
            [design(ready / "acceptance.md", "六个场景、操作与预期")],
        ),
        physical=(
            "pending",
            "实际带载电压、I²C 波形、热响应和装配均未测。",
            ["尚无实板测量记录。"],
            [design(CASE / "assembly.md", "接线与实板验收单")],
        ),
        delivery=(
            "blocked",
            "原生工程、固件和数字测试资料可复核。",
            ["仍需数字验收、工程审核及实板验证。"],
            [],
        ),
    )
    for key in (
        "requirements",
        "solution",
        "circuit",
        "firmware",
        "pcb",
        "agent_test",
        "user_test",
        "manufacturing",
        "physical",
        "delivery",
    ):
        entry = stage(key, updates)
        state = store.record(dict(base_revision=store.load()["revision"], stage=entry.pop("id"), **entry), ROOT)
    return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    arg = parser.parse_args()
    state = make(arg.output)
    print(state["revision"], [(s["id"], s["status"]) for s in state["stages"]])
