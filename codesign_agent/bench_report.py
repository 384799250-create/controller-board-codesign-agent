"""Readable, reproducible exports for an unexecuted board inspection plan."""

import csv
import io
import json
from pathlib import Path

WEB = Path(__file__).with_name("web")
PUBLIC = ("plan.json", "index.html", "points.csv", "checklist.md")


def title(report):
    b = report["basis"]
    return f"LM75B 温度扩展板 · 0x{b['i2c']['address']:02X}" if "i2c" in b else "N8R8 四路控制底板"


def point_info(r, p):
    part = r["basis"]["parts"].get(p["ref"], {})
    connect = r["wiring"].get(p["net"], {})
    gpio = "GPIO" + str(connect["gpio"]) if "gpio" in connect else ""
    steps = " ".join(x["id"] for x in r["steps"] if p["label"] in x["points"])
    return part, connect, gpio, steps


def points_csv(r):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(
        [
            "PCB_UUID",
            "位置",
            "逻辑脚",
            "网络",
            "GPIO",
            "外接端",
            "对应端",
            "型号",
            "立创编号",
            "探测说明",
            "原生X_mil",
            "原生Y_mil",
            "距板左_mm",
            "距板底_mm",
            "飞针记录号",
            "IPC行号",
            "独立空脚别名",
            "直接关联步骤",
            "原生ID",
            "计划_SHA256",
        ]
    )
    left, bottom, *_ = r["geometry"]["bounds"]
    for p in r["geometry"]["points"]:
        part, c, gpio, steps = point_info(r, p)
        row = [
            r["basis"]["pcb_uuid"],
            p["label"],
            p["pin"],
            p["net"] or "N/C",
            gpio,
            c.get("header"),
            c.get("peer"),
            part.get("mpn"),
            part.get("lcsc"),
            r["access"][p["access"]],
            p["x"],
            p["y"],
            f"{(p['x'] - left) * 0.0254:.4f}",
            f"{(p['y'] - bottom) * 0.0254:.4f}",
            " / ".join(map(str, p["probe"])),
            p["ipc"],
            p["alias"],
            steps,
            p["uid"],
            r["plan_sha256"],
        ]
        writer.writerow(
            [
                "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in row
            ]
        )
    return out.getvalue().encode("utf-8-sig")


def checklist(r):
    b = r["basis"]
    fw = r["firmware"]
    audit = r["contact_audit"]
    lines = [
        "# 板面测点与实板验收单 · " + title(r),
        "",
        "**待实测** · 仅核对嘉立创 EDA 工程及导出。无飞针实测、无上电记录，不表示用户、制造或实板通过。",
        "",
        f"- PCB2：{b['pcb_uuid']}，原生 PCB SHA256：`{b['source_files_sha256']['pcb_native']}`",
        f"- 本版计划：`{r['plan_sha256']}`",
        f"- IPC-D-356A：`{audit['ipc_sha256']}`，{audit['ipc_pads']} 焊盘 + {audit['ipc_vias']} 过孔",
        f"- 飞针导出：`{audit['probe_sha256']}`，{audit['probe_records']} 条，通孔排针每脚两条",
        (
            f"- 配套 BIN：`{fw['merged_sha256']}`，ELF：`{fw['elf_sha256']}`"
            if fw
            else "- 未绑定镜像，仅列硬件检验，不含固件验收。"
        ),
        "- [板面图](index.html) · [全部位置](points.csv) · [版本和逐点来源](plan.json)",
        "",
        (
            "元件面俯视，排针在下。原点取板框左下，毫米向右、向上增加；CSV 同时保留原生 mil。"
            "同脚多焊盘用 # 区分，V 编号为局部过孔索引。排针优先，核实实物可达性。"
        ),
        "",
        "板号 ______　批次 / 返修 ______　实测镜像 ______　仪器 / 校准 ______　环境 ______　执行人 / 日期 ______",
        "",
        "| 排针 | 网络 | 对应端 | GPIO | 距左 / 底 (mm) |",
        "| --- | --- | --- | --- | --- |",
    ]
    x, y, *_ = r["geometry"]["bounds"]
    for p in r["geometry"]["points"]:
        if p["access"] != "header":
            continue
        _, c, gpio, _ = point_info(r, p)
        peer = c.get("peer", "、".join(k for k in b["nets"][p["net"]] if k.startswith("U1.")))
        lines.append(
            f"| {p['pin']} | {p['net']} | {peer} | {gpio} | {(p['x'] - x) * 0.0254:.3f} / {(p['y'] - y) * 0.0254:.3f} |"
        )
    for s in r["steps"]:
        lines.extend(
            [
                "",
                f"## {s['id']}　{s['title']}",
                "",
                "定位：" + "、".join(s["points"]),
                "",
                s["action"],
                "",
                "判据：" + s["expect"],
                "",
                "留存：" + s["record"],
                "",
                "实测及单位 ____________________　异常 / 判定 __________　原始证据编号 ______________",
            ]
        )
    return "\n".join(lines) + "\n"


def page(*, report=None, revision=None, digest=None):
    template = (WEB / "bench.html").read_text(encoding="utf-8")
    if report:
        css = "<style>" + (WEB / "bench.css").read_text(encoding="utf-8") + "</style>"
        data = json.dumps(report, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace(
            "<", "\\u003c"
        )
        js = (
            '<script type="application/json" id="snapshot">'
            + data
            + "</script><script>"
            + (WEB / "bench.js").read_text(encoding="utf-8")
            + "</script>"
        )
        attrs = ""
    else:
        css = '<link rel="stylesheet" href="/bench.css">'
        attrs = f' data-revision="{revision}" data-plan="{digest}"'
        js = '<script src="/bench.js"></script>'
    return (
        template.replace("<!--style-->", css)
        .replace("<body>", f"<body{attrs}>")
        .replace("<!--script-->", js)
    )


def files(r):
    return {
        "plan.json": (json.dumps(r, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode(),
        "index.html": page(report=r).encode(),
        "points.csv": points_csv(r),
        "checklist.md": checklist(r).encode(),
    }
