"""Readable exports, separate from the JLCEDA source and the actual production files."""

import csv
from io import StringIO
from pathlib import Path

from .production import dump

WEB = Path(__file__).parent / "web"


def pad_csv(report):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "位号",
            "制造商型号",
            "立创编号",
            "原生封装",
            "分组",
            "顶视角度°",
            "焊盘",
            "网络",
            "焊盘 UID",
            "单板中心 X mm",
            "单板中心 Y mm",
            "送审中心 X mm",
            "送审中心 Y mm",
            "焊盘 X mm",
            "焊盘 Y mm",
            "IPC 行",
            "飞针行",
            "钢网来源",
            "钢网 mm²",
            "超出焊盘 mm²",
            "超出顶铜 mm²",
            "超出阻焊 mm²",
            "钢网轮廓偏差 mm",
            "丝印到阻焊 mm",
            "装配复核 SHA256",
        ]
    )
    for pad in report["pads"]:
        part = report["parts"][pad["ref"]]
        a = pad["paste"]
        areas = a["outside_mm2"] if a else {}
        row = [
            part["ref"],
            part["mpn"],
            part["lcsc"],
            part["footprint"],
            part["group"].upper(),
            part["rotation"],
            pad["label"],
            pad["net"],
            pad["uid"],
            *part["origin_mm"],
            *part["review_mid_mm"],
            *pad["xy_mm"],
            pad["ipc_line"],
            " / ".join(map(str, pad["probe_rows"])),
            a["source"] if a else "THT",
            a["area_mm2"] if a else "",
            *(areas.get(k, "") for k in ("pad", "copper", "mask")),
            a["contour_delta_mm"] if a else "",
            pad["silk_gap_mm"],
            report["assembly_sha256"],
        ]
        writer.writerow(
            [
                "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in row
            ]
        )
    return stream.getvalue().encode("utf-8-sig")


def xy(values):
    return ", ".join(str(n) for n in values)


def concerns(report):
    stats = report["stats"]
    concerns = []
    for field, name in (("mask", "阻焊开窗"), ("copper", "实际顶铜")):
        labels = stats["overhangs"][field]
        if labels:
            concerns.append(
                f"{len(labels)} 个钢网开口超出{name}，需核对印刷与补偿：{'、'.join(sorted(labels))}。"
            )
    concerns.append(
        f"最近丝印到阻焊为 {stats['min_silk_gap_mm']} mm（{stats['closest_silk_pad']}），需核对生产工艺。"
    )
    if report["comparison"]["indistinguishable_silk"]:
        concerns.append("两版铜层接线不同，丝印无法区分。投板前需确定版本标识或可追溯的分批管理方式。")
    return concerns


def markdown(r):
    s = r["stats"]
    frame = r["frame"]
    review = r["review"]
    rows = [
        "# 嘉立创 EDA 原生工程 · 装配复核",
        "",
        "**本地几何与物料核对完成，工艺待确认，未放行。** 本记录不签发工程审核、供料角、库存、实测或实板结论。",
        "",
        f"- 工程 {r['project']} · PCB {r['basis']['pcb_uuid']} · {r['basis']['source_files_sha256']['pcb_native']}",
        f"- 送审稿 {review['revision']} · {review['candidate_sha256']}",
        f"- 顶视，单位 mm；原点平移 ({xy(frame['translation_mm'])})，不旋转、不镜像。1 脚为原生物理焊盘，送审 1 脚坐标按平移推算，不是厂方贴装机数据。",
        f"- 原生 BOM {s['bom_groups']} 组，{s['parts']} 件，{s['smd']} SMD + {s['tht']} THT；CPL 单轴最大偏差 {s['max_cpl_error_mm']} mm。",
        f"- {s['pads']} 个实体焊盘，顶面 {s['top_mask']} 个阻焊开窗，{s['top_paste']} 个钢网开口，其中 {s['custom_paste']} 个来自独立 FILL。",
        f"- 钢网最大轮廓偏差 {s['max_paste_error_mm']:.9f} mm，阻焊 {s['max_mask_error_mm']:.9f} mm。导出舍入界限不代表工厂公差。",
        f"- 装配复核 {r['assembly_sha256']}",
        "",
        "## 本地发现",
        "",
        *["- " + v for v in concerns(r)],
    ]
    if frame["panel"]:
        rows += ["- 单联载框 CAM 提案已按原产品重新生成并比对，未创建 EDA 载框或执行载框 DRC。"]
    if s["thermal"]:
        t = s["thermal"]
        rows += [
            f"- U1.41 分为 {t['segments']} 块，{t['holes']} 个热孔，整组外接矩形钢网覆盖约 {t['envelope_coverage_pct']}%；未核准填塞、钢网厚度或焊接工艺。"
        ]
    d = r["comparison"]
    rows += [
        "",
        "## 旧版与当前送审稿的电气区别",
        "",
        f"- 基线 {d['baseline']} · {review['change_comparison']['baseline_sha256']}",
        f"- 当前原生丝印：{' / '.join(d['markings'])}。上下丝印几何对称差 {d['silk_delta_mm2']} mm²。",
        "- 从两版 CAM 铜和镀通孔追踪，沿用同一位号及坐标。仅追踪本例接口或地址跳线，不代表实板测量。",
    ]
    for change in d["changed"]:
        rows.append(f"- {change['pin']}：原连 {change['before']} → 本版连 {change['now']}。")
    # The stored JSON uses sorted keys. Keep the same top/bottom order after reload.
    for layer in (".GTL", ".GBL"):
        area = d["copper"][layer]
        rows.append(f"- 产品范围 {layer}：新增 {area['added_mm2']} mm²，移除 {area['removed_mm2']} mm²。")
    rows += [
        "",
        "## 逐位号顶视核对（mm）",
        "",
        "| 位号 | 型号 · 立创编号 | 分组 | 角度 | 单板原点 | 送审中心 | 单板 1 脚 | 1 脚网络 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for p in r["parts"].values():
        rows.append(
            f"| {p['ref']} | {p['mpn']} · {p['lcsc']} | {p['group'].upper()} | {p['rotation']}° | {xy(p['origin_mm'])} | {xy(p['review_mid_mm'])} | {xy(p['pin1_mm'])} | {p['pin1_net'] or '无网'} |"
        )
    rows += [
        "",
        "## 钢网超出面积（mm²）",
        "",
        "| 焊盘 | 来源 | 名义焊盘外 | 实际顶铜外 | 阻焊开窗外 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for p in r["pads"]:
        if p["flags"]:
            a = p["paste"]
            o = a["outside_mm2"]
            rows.append(
                f"| {p['label']} | {a['source']} | {o['pad']:.7f} | {o['copper']:.7f} | {o['mask']:.7f} |"
            )
    rows += ["", "## 原送审稿未关闭事项", "", *[f"- {b['id']}：{b['action']}" for b in review["blockers"]]]
    return "\n".join(rows) + "\n"


def files(r):
    return {"assembly.json": dump(r) + b"\n", "pads.csv": pad_csv(r), "review.md": markdown(r).encode()}


def page(revision, identity):
    template = (WEB / "assembly.html").read_text(encoding="utf-8")
    return template.replace("__REV__", str(revision)).replace("__IDENTITY__", identity)
