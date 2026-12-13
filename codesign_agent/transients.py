"""Reviewed linear and switched RC fixtures. SI units internally; no user-supplied decks."""

import itertools
import math
from bisect import bisect_left
from dataclasses import dataclass

from .production import need


@dataclass(frozen=True)
class Case:
    key: str
    kind: str
    title: str
    group: str
    params: dict
    stop: float
    step: float
    vectors: tuple

    def contract(self):
        return {
            "id": self.key,
            "kind": self.kind,
            "title": self.title,
            "group": self.group,
            "parameters": self.params,
            "stop_s": self.stop,
            "max_step_s": self.step,
            "vectors": list(self.vectors),
        }


def studies(basis):
    parts = basis["parts"]

    def value(ref, corner=0):
        part = parts[ref]
        return part["nominal_si"] * (1 + corner * part["tolerance_pct"] / 100)

    if "i2c" in basis:
        bus = basis["i2c"]
        for key, title, corner, v, pf, leak, ron, stress in [
            ("bus-nom", "标称负载", 0, 3.3, bus["line_pf"], 0, 100, False),
            ("bus-high-r", "上拉电阻上限", 1, 3.3, bus["line_pf"], 0, 100, False),
            ("bus-leak", "低电压与漏电假设", 1, 3.2, bus["line_pf"], 12, 100, False),
            ("bus-sink", "高电压与最小上拉电阻", -1, 3.4, bus["line_pf"], 0, 100, False),
            ("bus-width", "线电容增加 20%", 1, 3.2, 180, 12, 100, True),
            ("bus-heavy", "线电容翻倍", 1, 3.2, 300, 12, 100, True),
            ("bus-weak", "下拉能力不足", -1, 3.4, bus["line_pf"], 0, 1500, True),
        ]:
            yield Case(
                key,
                "bus",
                title,
                "stress" if stress else "screen",
                {
                    "vdd_v": v,
                    "r1_ohm": value("R1", corner),
                    "r2_ohm": value("R2", corner),
                    "cap_pf": pf,
                    "sink_ohm": ron,
                    "leak_ua": leak,
                    "clock_hz": bus["frequency_hz"],
                },
                20e-6,
                5e-9,
                ("vdd33", "sda", "scl"),
            )
    else:
        for key, title, corner, scale, ramp, off, stress in [
            ("start-nom", "常规上电", 0, 1, 1, 0, False),
            ("start-fast", "最小 RC，快速上电", -1, 1, 0.1, 0, False),
            ("start-large", "最大 RC，常规上电", 1, 1, 1, 0, False),
            ("start-derated", "有效电容减半", -1, 0.5, 1, 0, True),
            ("start-slow", "慢爬升", -1, 1, 50, 0, True),
            ("restart-short", "短时断电", 1, 1, 1, 1, True),
            ("restart-long", "较长断电", 1, 1, 1, 50, True),
        ]:
            yield Case(
                key,
                "start",
                title,
                "stress" if stress else "screen",
                {
                    "vdd_v": 3.3,
                    "r1_ohm": value("R1", corner),
                    "c3_f": value("C3", corner) * scale,
                    "ramp_ms": ramp,
                    "off_ms": off,
                    "fall_ms": 0.1 if off else 0,
                },
                (ramp + off + (0.1 if off else 0) + 32) * 1e-3,
                10e-6,
                ("vdd33", "en"),
            )
        for key, title, width in [
            ("reset-long", "外部复位 1 ms", 1000),
            ("reset-short", "外部复位 100 µs", 100),
        ]:
            yield Case(
                key,
                "reset",
                title,
                "stress" if width == 100 else "screen",
                {
                    "vdd_v": 3.3,
                    "r1_ohm": value("R1", -1),
                    "c3_f": value("C3", 1),
                    "sink_ohm": 100,
                    "pulse_us": width,
                },
                0.022,
                5e-6,
                ("vdd33", "en"),
            )

    kit = "i2c" in basis
    for key, title, source, corner, derate in [
        ("rail-nom", "标称去耦与低源阻", 1 if kit else 0.12, 0, 1),
        ("rail-derated", "最小容差并折半", 1 if kit else 0.12, -1, 0.5),
        ("rail-weak", "高源阻", 40 if kit else 0.7, -1, 0.5),
    ]:
        caps = {ref: value(ref, corner) * derate for ref in (["C1"] if kit else ["C1", "C2"])}
        yield Case(
            key,
            "rail",
            title,
            "screen" if key == "rail-nom" else "stress",
            {
                "vdd_v": 3.3,
                "source_ohm": source,
                "caps_f": caps,
                "idle_ma": 0.1 if kit else 50,
                "peak_ma": basis["allocation_ma"] if kit else basis["controller_ma"],
                "ramp_us": 0.2,
                "floor_v": basis["rail_v"]["min_v"],
                "device_min_v": 2.8 if kit else 3.0,
            },
            30e-6,
            10e-9,
            ("src", "vdd33"),
        )


def drive(case):
    p = case.params
    v = p["vdd_v"]
    if case.kind == "start":
        t = (p["off_ms"] + p["fall_ms"]) * 1e-3
        return ([(0, v), (p["fall_ms"] * 1e-3, 0)] if t else []) + [(t, 0), (t + p["ramp_ms"] * 1e-3, v)]
    if case.kind == "rail":
        a, b = p["idle_ma"] * 1e-3, p["peak_ma"] * 1e-3
        tr = p["ramp_us"] * 1e-6
        return [(0, a), (2e-6, a), (2e-6 + tr, b), (12e-6, b), (12e-6 + tr, a)]
    return [(0, v)]


def gates(case):
    if case.kind == "bus":
        period = 1 / case.params["clock_hz"]
        return {
            "sda": [(0, 1), (2e-6, 0), (12e-6, 1)],
            "scl": [(0, 1), (period / 2, 0), (period, 1), (1.5 * period, 0)],
        }
    if case.kind == "reset":
        return {"en": [(0, 0), (100e-6, 1), (100e-6 + case.params["pulse_us"] * 1e-6, 0)]}
    return {}


def pwl(points):
    return "PWL(" + " ".join(f"{t:.14g} {v:.14g}" for t, v in points) + ")"


def deck(case):
    p = case.params
    rows = [
        "JLCEDA local circuit: " + case.key,
        ".options reltol=1e-7 abstol=1e-13 vntol=1e-9 method=trap",
        ".temp 25",
    ]
    if case.kind == "rail":
        rows += [
            f"Vsource src 0 {p['vdd_v']}",
            f"Rsource src vdd33 {p['source_ohm']}",
            "Iload vdd33 0 " + pwl(drive(case)),
        ]
        rows += [f"{ref} vdd33 0 {cap:.14g}" for ref, cap in p["caps_f"].items()]
    else:
        rows.append("Vrail vdd33 0 " + (pwl(drive(case)) if case.kind == "start" else str(p["vdd_v"])))
        if case.kind == "bus":
            for i, net in enumerate(("sda", "scl"), 1):
                rows += [
                    f"R{i} vdd33 {net} {p[f'r{i}_ohm']:.14g}",
                    f"Cline{i} {net} 0 {p['cap_pf']}p",
                    f"Ileak{i} {net} 0 {p['leak_ua']}u",
                ]
        else:
            rows += [f"R1 vdd33 en {p['r1_ohm']:.14g}", f"C3 en 0 {p['c3_f']:.14g}"]
    if gates(case):
        rows.append(f".model drain SW(Ron={p['sink_ohm']} Roff=1e12 Vt=0.5 Vh=0)")
        for net, edges in gates(case).items():
            points = [edges[0]]
            for t, level in edges[1:]:
                points += [(t - 0.5e-12, 1 - level), (t + 0.5e-12, level)]
            rows += [f"Vctl{net} ctl{net} 0 " + pwl(points), f"S{net} {net} 0 ctl{net} 0 drain"]
    rows += [
        ".control",
        "set wr_vecnames",
        "set wr_singlescale",
        "set numdgt=13",
        f"tran {case.step:.14g} {case.stop:.14g} 0 {case.step:.14g}",
        "wrdata curve.dat " + " ".join(f"v({n})" for n in case.vectors),
        "quit",
        ".endc",
        ".end",
    ]
    return "\n".join(rows) + "\n"


def piecewise(points, t):
    for (a, u), (b, v) in itertools.pairwise(points):
        if t < b:
            return u + (v - u) * (t - a) / (b - a)
    return points[-1][1]


def ramp_solution(points, tau, t):
    """Exact response of tau*y' + y = x(t) with an initial DC operating point."""
    y = points[0][1]
    for i, (start, x) in enumerate(points):
        if start >= t:
            break
        end, x1 = points[i + 1] if i + 1 < len(points) else (t, x)
        dt = min(end, t) - start
        slope = (x1 - x) / (end - start)
        y += (x - y) * (-math.expm1(-dt / tau)) + slope * (dt + tau * math.expm1(-dt / tau))
    return y


def switched_solution(p, edges, r, cap, t):
    """Ideal gate times, instantaneous switching. Ron/Roff parallel Thevenin solution."""
    for i, (start, closed) in enumerate(edges):
        g = 1 / r + (1 / p["sink_ohm"] if closed else 1e-12)
        dc = (p["vdd_v"] / r - p.get("leak_ua", 0) * 1e-6) / g
        if not i:
            y = dc
        if start >= t:
            break
        dt = min(t, edges[i + 1][0] if i + 1 < len(edges) else t) - start
        y = dc + (y - dc) * math.exp(-dt * g / cap)
    return y


def crosscheck(case, curve):
    p, points, switches = case.params, drive(case), gates(case)
    if case.kind == "rail":
        tau = p["source_ohm"] * sum(p["caps_f"].values())
        target = [(t, p["vdd_v"] - p["source_ohm"] * a) for t, a in points]
    errors = {k: 0 for k in case.vectors}
    for t, *measured in curve:
        expected = [piecewise(points, t) if case.kind == "start" else p["vdd_v"]]
        if case.kind == "rail":
            expected.append(ramp_solution(target, tau, t))
        elif case.kind == "start":
            expected.append(ramp_solution(points, p["r1_ohm"] * p["c3_f"], t))
        else:
            for i, net in enumerate(case.vectors[1:], 1):
                c = p["cap_pf"] * 1e-12 if case.kind == "bus" else p["c3_f"]
                expected.append(switched_solution(p, switches[net], p[f"r{i}_ohm"], c, t))
        for net, v, want in zip(case.vectors, measured, expected, strict=True):
            errors[net] = max(errors[net], abs(v - want))
    need(max(errors.values()) < 0.0005, f"Closed-form model differs: {case.key}: {errors}")
    return errors


def crossing(points, column, threshold, start, end, rising=True):
    """Linearly interpolate crossings only within the chosen edge window."""
    sign = 1 if rising else -1
    for a, b in itertools.pairwise(points):
        if b[0] < start or a[0] > end:
            continue
        low, high = a[column], b[column]
        if sign * (low - threshold) <= 0 < sign * (high - threshold):
            t = a[0] + (threshold - low) * (b[0] - a[0]) / (high - low)
            if start <= t <= end:
                return t
    return None


def sample(points, column, t):
    i = bisect_left(points, (t,))
    if i == 0:
        return points[i][column]
    if i == len(points):
        return points[-1][column]
    a, b = points[i - 1 : i + 1]
    return a[column] + (b[column] - a[column]) * (t - a[0]) / (b[0] - a[0])


def elapsed_us(end, start):
    return None if start is None or end is None else (end - start) * 1e6


def evaluate(case, curve):
    errors = crosscheck(case, curve)
    p = case.params
    v = p["vdd_v"]
    flags, metrics = [], {}
    if case.kind == "start":
        stable = drive(case)[-1][0]
        en = sample(curve, 2, stable)
        leaving = crossing(curve, 2, v * 0.25, stable, case.stop)
        release = crossing(curve, 2, v * 0.75, stable, case.stop)
        # No reset/logic claim while the supply is out of spec. A crossing
        # before stabilization counts as zero *guaranteed* margin, not tSTBL.
        low = elapsed_us(leaving, stable) if en <= v * 0.25 and leaving is not None else 0
        metrics.update(
            stable_s=stable,
            en_at_stable_v=en,
            guaranteed_low_us=low,
            high_after_stable_us=elapsed_us(release, stable),
            high_at_stable=en >= v * 0.75,
        )
        if low < 50:
            flags.append("EN_LOW_WINDOW")
        if release is None and en < v * 0.75:
            flags.append("EN_HIGH_MISSING")
        if p["off_ms"]:
            metrics["max_en_above_supply_v"] = max(en_v - rail for t, rail, en_v in curve)
            if metrics["max_en_above_supply_v"] > 0.3:
                flags.append("OFF_RAIL_CLAMP_UNKNOWN")
    elif case.kind == "reset":
        _, (begin, _), (end, _) = gates(case)["en"]
        falling = crossing(curve, 2, 0.25 * v, begin, end, False)
        rising = crossing(curve, 2, 0.25 * v, end, case.stop)
        high = crossing(curve, 2, 0.75 * v, end, case.stop)
        low = elapsed_us(rising, falling)
        metrics.update(
            min_en_v=min(row[2] for row in curve),
            guaranteed_low_us=low or 0,
            high_after_release_us=elapsed_us(high, end),
        )
        if low is None or low < 50:
            flags.append("RESET_LOW_WINDOW")
        if high is None:
            flags.append("EN_HIGH_MISSING")
    elif case.kind == "rail":
        floor = min(row[2] for row in curve)
        metrics.update(
            min_rail_v=floor,
            droop_mv=(curve[0][2] - floor) * 1e3,
            rail_at_1us_v=sample(curve, 2, 3e-6),
            rail_end_v=curve[-1][2],
        )
        if floor < p["floor_v"]:
            flags.append("RAIL_BUDGET")
        if floor < p["device_min_v"]:
            flags.append("DEVICE_SUPPLY")
    else:
        for i, net in enumerate(case.vectors[1:], 2):
            events = gates(case)[net]
            begin, end = events[1][0], events[2][0]
            tr30, tr70 = [crossing(curve, i, f * v, begin, end) for f in (0.30, 0.70)]
            tf70, tf30 = [crossing(curve, i, f * v, end, case.stop, False) for f in (0.70, 0.30)]
            lo, hi = min(row[i] for row in curve), max(row[i] for row in curve)
            rise, fall = elapsed_us(tr70, tr30), elapsed_us(tf30, tf70)
            m = metrics[net] = {
                "vol_v": lo,
                "voh_v": hi,
                "rise_ns": None if rise is None else rise * 1e3,
                "fall_ns": None if fall is None else fall * 1e3,
            }
            if lo > 0.25 * v or lo > 0.4 or hi < 0.75 * v:
                flags.append(net.upper() + "_LEVEL")
            if rise is None or rise > 1:
                flags.append(net.upper() + "_RISE")
            if fall is None or fall > 0.3:
                flags.append(net.upper() + "_FALL")
            if net == "scl":
                tr2 = crossing(curve, i, 0.30 * v, events[3][0], case.stop)
                m.update(high_us=elapsed_us(tf70, tr70), low_us=elapsed_us(tr2, tf30))
                if (m["high_us"] or 0) < 4 or (m["low_us"] or 0) < 4.7:
                    flags.append("SCL_WIDTH")
    return {
        **case.contract(),
        "samples": len(curve),
        "max_error_v": errors,
        "metrics": metrics,
        "flags": flags,
        "result": "review" if flags else "within_model",
    }
