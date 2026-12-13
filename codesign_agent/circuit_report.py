"""Readable, self-contained view over a versioned, independently checked study."""

import json
from html import escape
from pathlib import Path

from .production import need

MESSAGES = {
    "EN_HIGH_MISSING": "观察窗口内未进入保证高电平区",
    "RESET_LOW_WINDOW": "EN 低于 0.25 VDD 的时间不足 50 µs",
    "OFF_RAIL_CLAMP_UNKNOWN": "掉电期间 EN 高于电源超过 0.3 V，钳位与反向供电未知",
    "DEVICE_SUPPLY": "低于器件建议供电下限",
}
for net in ("SDA", "SCL"):
    MESSAGES[net + "_LEVEL"] = f"{net} 超出共同电平筛查范围"


def findings(case):
    """Report the missed threshold rather than making readers decode a flag."""
    m = case["metrics"]
    lines = []
    for key in case["flags"]:
        if key == "SCL_WIDTH":
            for field, label, limit in (("high_us", "高", 4.0), ("low_us", "低", 4.7)):
                width = m["scl"][field]
                if (width or 0) < limit:
                    lines.append(f"SCL {label}脉宽 {number(width, 'µs')}，要求 ≥{limit} µs")
        elif key.endswith(("_RISE", "_FALL")):
            net, slope = key.split("_")
            label, field, limit = ("上升", "rise_ns", 1000) if slope == "RISE" else ("下降", "fall_ns", 300)
            lines.append(f"{net} {label} {number(m[net.lower()][field], 'ns', 1)}，要求 ≤{limit} ns")
        elif key == "EN_LOW_WINDOW":
            lines.append(f"供电稳定时 EN {number(m['en_at_stable_v'], 'V')}，无法保证低电平保持 50 µs")
        elif key == "RAIL_BUDGET":
            lines.append(f"最低 {number(m['min_rail_v'], 'V', 4)}，低于板端 3.2 V 预算")
        else:
            lines.append(MESSAGES[key])
    return lines


def describe(basis):
    kit = "i2c" in basis
    common = [
        "嘉立创原生 PCB、编辑器回读、PCB 网表和两份 CAM 重算。DRC 沿用已有导出。局部模型不证明整板、固件、热、射频、焊接或实物通过。",
        "25 °C；公差来自网表。电容为理想元件，折半仅作灵敏度假设，未拟合直流偏压、老化、温度、ESR、ESL、回流或走线寄生。",
        "供电模型用 3.3 V 理想源串电阻，负载 2 µs 开始爬升、12 µs 开始下降，边沿均 0.2 µs。源阻和电流脉冲是试算值，预算不是负载实测；未建稳压器控制环或限流。",
        "以分段解析解逐点核查 ngspice，偏差须小于 0.5 mV。波形插值取交点，未求芯片内部阈值。压力工况超限需要复核，并不等于已知实际故障。",
    ]
    if kit:
        assumptions = [
            f"{basis['kit']} {basis['revision']}，线束 {basis['cable_mm']} mm。开漏，未启用额外上拉；单线 150 pF 含器件、线束与板，非从线长推算。SDA、SCL 为独立边沿激励，不构成温度事务。",
            "100 kHz、50% 命令占空比；不含控制器等待高电平、时钟拉伸与毛刺滤波；假设开关 100 Ω（弱驱动 1.5 kΩ）、关断 1 TΩ，0 或 12 µA 每线恒定漏电，不是芯片模型。3.2/3.4 V 时沿用比例作估计。",
            "标准模式 30–70% 上升 ≤1000 ns，70–30% 下降 ≤300 ns；SCL 高 ≥4.0 µs、低 ≥4.7 µs。按 70% 到 70%、30% 到 30% 取宽。共同电平筛查 25%/75%，低电平另看 0.4 V；LM75B 的 0.4 V 条件为 3 mA，不作真实驱动承诺。",
            "C1 供电试算为 0.1→3 mA 整支路阶跃；2.8 V 是传感器下限，3.2 V 为本案板端下限。总线与电源分别求解，未模拟成品板电源。",
        ]
        steps = [
            "核对开发板版本、USB-UART 单路供电、线束和附加上拉。J1.4 作地，对照开发板 J1.12 / J1.15 与扩展板 J1.2 / J1.3，记录探头电容、实际频率和占空比。",
            "同时量 SDA、SCL 的 VOL、上升、下降与高低脉宽；分别看主控写入、从机应答，核查起止、建立和保持。边沿通过不代表脉宽足够。",
            "在 J1.1 和 C1.1 / U1.8 量满载电压、跌落及恢复；记录线束长度、温度、实际负载和地址应答。先核对实测，再评估时序或上拉调整。",
        ]
        refs = [
            "NXP LM75B Rev 6.1，表 18–19",
            "NXP UM10204 Rev.7，表 11、p.50",
            "TI SLVA689A，pp.3–4",
            "乐鑫 ESP32-S3 v2.2 表 5-4、DevKitC-1 v1.1 原理图 p.2",
        ]
    else:
        assumptions = [
            "EN 上电由 R1/C3 决定。以板端线性爬升结束作稳定时刻，要求此后至少 50 µs 留在 ≤0.25 VDD 的保证低区，另报 ≥0.75 VDD 的时刻。比仅检查高阈值更保守；中间区不判定。",
            "掉电从已充电稳态开始；输入级钳位、电源放电路径、内部电源轨未知，超出正常供电范围只能看被动残压。外部复位按 J1.3 通过 100 Ω 拉低，释放后 RC 继续充电，未建内部上拉和漏电。",
            "C1+C2 试算 50→500 mA，未计模组内部储能。3.0 V 是模组推荐下限，3.2 V 为本案板端下限。上电、复位、带载分别求解。",
        ]
        steps = [
            "J1.2 就近取地，双通道记录 J1.1 / U1.2 的 VDD33 和 J1.3 / U1.3 的 EN。测最快、最慢实际电源与重复上电，记录稳定时刻、低区持续时间、启动日志。",
            "核对复位器输出阻抗和低脉宽，量 EN 实际低电平是否达到 50 µs；记录掉电残压，核查外部接口反向供电、内部钳位与 BOOT 状态。",
            "在 C1 / C2 和模组电源脚测负载突变、最低电压与恢复，记录电源型号、线阻、负载、探头带宽和温度。必要时复核复位监控方案。",
        ]
        refs = [
            "乐鑫 ESP32-S3-WROOM-1/1U v1.8 表 4-6、6-2、6-3 和 p.41",
            "乐鑫 ESP32-S3 硬件设计指南 · Chip Power-up and Reset Timing",
        ]
    return {"assumptions": assumptions + common, "measurements": steps, "references": refs}


def number(x, unit="", digits=3):
    return "未跨越" if x is None else f"{x:.{digits}f} {unit}".strip()


def readings(c):
    m, p = c["metrics"], c["parameters"]
    if c["kind"] == "bus":
        rows = []
        for net in ("scl", "sda"):
            data = m[net]
            for k, label, unit in [
                ("rise_ns", "上升", "ns"),
                ("fall_ns", "下降", "ns"),
                ("vol_v", "低电平", "V"),
                ("voh_v", "高电平", "V"),
                ("high_us", "高脉宽", "µs"),
                ("low_us", "低脉宽", "µs"),
            ]:
                if k in data:
                    rows.append((net.upper() + " " + label, number(data[k], unit)))
        return rows
    if c["kind"] == "rail":
        return [
            ("最低电压", number(m["min_rail_v"], "V", 4)),
            ("跌落", number(m["droop_mv"], "mV")),
            ("负载上升后 1 µs", number(m["rail_at_1us_v"], "V", 4)),
            ("结束时", number(m["rail_end_v"], "V", 4)),
        ]
    rows = [("保证低区", number(m["guaranteed_low_us"], "µs"))]
    if c["kind"] == "reset":
        return rows + [
            ("最低 EN", number(m["min_en_v"], "V")),
            ("释放至高区", number(m["high_after_release_us"], "µs")),
        ]
    rows.extend(
        [
            ("稳定时 EN", number(m["en_at_stable_v"], "V")),
            ("稳定至高区", "已在高区" if m["high_at_stable"] else number(m["high_after_stable_us"], "µs")),
        ]
    )
    if p["off_ms"]:
        rows.append(("EN 超过电源", number(m["max_en_above_supply_v"], "V")))
    return rows


def conditions(case):
    p = case["parameters"]
    if case["kind"] == "bus":
        return f"{p['vdd_v']} V · R1/R2 {p['r1_ohm']:g} Ω · 每线 {p['cap_pf']} pF · 漏电 {p['leak_ua']} µA · 下拉 {p['sink_ohm']} Ω"
    if case["kind"] == "rail":
        caps = " + ".join(f"{r} {c * 1e6:g} µF" for r, c in p["caps_f"].items())
        return f"{caps} · 源阻 {p['source_ohm']} Ω · {p['idle_ma']} → {p['peak_ma']} mA"
    rc = f"R1 {p['r1_ohm']:g} Ω · C3 {p['c3_f'] * 1e6:g} µF"
    if case["kind"] == "reset":
        return rc + f" · 下拉 {p['sink_ohm']} Ω / {p['pulse_us']} µs"
    return (
        rc
        + f" · 爬升 {p['ramp_ms']} ms"
        + (f" · 下降 0.1 ms / 断电 {p['off_ms']} ms" if p["off_ms"] else "")
    )


def names(report):
    b = report["basis"]
    return (
        ("LM75B 温度扩展板", f"0x{b['i2c']['address']:02X} · {b['kit']} {b['revision']}")
        if "i2c" in b
        else ("N8R8 四路控制底板", b["parts"]["U1"]["mpn"] + " · " + b["parts"]["U1"]["lcsc"])
    )


def markdown(report):
    b = report["basis"]
    title, detail = names(report)
    lines = [
        f"# {title}｜局部电路分析",
        "",
        detail,
        f"嘉立创 PCB2 · {b['pcb_uuid']} · ngspice {report['tool']['version']} · {len(report['cases'])} 个工况，{len(report['review'])} 个需复核。",
        "",
        "[查看交互波形](index.html) · [实际 PCB 铜层](pcb/target-pcb.svg) · [参数、逐项结果和文件摘要](circuit-report.json)",
        "",
        "工况超限只反映指定边界。用户验收 pending，整板、实物和制造未放行。",
        "",
        "| 工况 | 条件 | 读数 | 判读 |",
        "| --- | --- | --- | --- |",
    ]
    for c in report["cases"]:
        hits = "；".join(findings(c)) or "模型内未超限"
        data = "；".join(" ".join(row) for row in readings(c))
        tag = "压力" if c["group"] == "stress" else "筛查"
        lines.append(f"| [{c['title']}]({c['id']}/case.cir) · {tag} | {conditions(c)} | {data} | {hits} |")
    for section, key in (
        ("上板测量", "measurements"),
        ("假设与边界", "assumptions"),
        ("依据", "references"),
    ):
        lines.extend(["", "## " + section, "", *["- " + s for s in report["notes"][key]]])
    lines.extend(
        [
            "",
            "## 版本",
            "",
            f"分析 SHA256：{report['study_sha256']}",
            "",
            f"设计 SHA256：{b['design_sha256']}",
            "",
        ]
    )
    lines.extend(f"- {k}：{v}" for k, v in b["source_files_sha256"].items())
    return "\n".join(lines) + "\n"


def payload(report, curves):
    b = report["basis"]
    title, detail = names(report)
    cases = []
    for c in report["cases"]:
        # Keep all adaptive samples. Quantize only the browser display, not the evidence.
        view = {k: c[k] for k in ("id", "kind", "title", "group", "vectors", "parameters")}
        units = 1e3 if c["kind"] in ("start", "reset") else 1e6
        view.update(
            values=readings(c),
            flags=findings(c),
            condition=conditions(c),
            unit="ms" if units == 1e3 else "µs",
            points=[[round(row[0] * units, 9), *[round(y, 7) for y in row[1:]]] for row in curves[c["id"]]],
        )
        cases.append(view)
    return {
        "title": title,
        "detail": detail,
        "pcb": b["pcb_uuid"],
        "key": report["study_sha256"],
        "native": b["source_files_sha256"]["pcb_native"],
        "tool": report["tool"]["version"],
        "notes": report["notes"],
        "cases": cases,
        "nets": b["nets"],
        "parts": b["parts"],
    }


def html(report, curves):
    title, _ = names(report)
    # Keep the byte format of archived pcb-circuit-v1 standalone reports.
    web = Path(__file__).parent / "web"
    style = (web / "circuit.css").read_text(encoding="utf-8")
    script = (web / "circuit.js").read_text(encoding="utf-8")
    data = json.dumps(
        payload(report, curves), ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    return page(
        title,
        "仅局部模型 · 用户未验收 · 实板待测",
        style=f"<style>\n{style}</style>",
        script=f'<script>\n"use strict";\nconst study={data};\n{script}</script>',
        navigation="",
        links='<a href="pcb/target-pcb.svg">查看 PCB 铜层</a><a href="circuit-report.json">完整记录</a>',
    )


def page(title, scope, *, style, script, navigation, links, attributes=""):
    """Render the local template. Only the standalone export embeds code/data inline."""
    template = (Path(__file__).parent / "web/circuit.html").read_text(encoding="utf-8")
    substitutions = {
        "title": escape(title),
        "scope": escape(scope),
        "attributes": attributes,
        "style": style,
        "navigation": navigation,
        "links": links,
        "script": script,
    }
    for name, value in substitutions.items():
        marker = "{{" + name + "}}"
        need(marker in template, "Missing circuit report template field: " + name)
        template = template.replace(marker, value)
    return template
