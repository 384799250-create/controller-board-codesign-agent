"""Screen simultaneous samples without the solver, component model or driver schedule."""

from bisect import bisect_left
from dataclasses import dataclass
from itertools import pairwise
from math import isclose

from .production import need

# Screening resolution, not instrument bandwidth or an uncertainty guarantee.
STEP = {"rail": 20e-9, "bus": 10e-9, "start": 10e-6, "restart": 10e-6, "reset": 5e-6}


@dataclass(frozen=True)
class Edge:
    rising: bool
    begin: float
    end: float
    start_index: int
    end_index: int


def crossing(times, signal, rail, i, fraction):
    """Solve v(t) - fraction * rail(t) = 0 on the bracketing segment."""
    a = signal[i - 1] - fraction * rail[i - 1]
    b = signal[i] - fraction * rail[i]
    return times[i - 1] - a * (times[i] - times[i - 1]) / (b - a)


def edges(times, signal, rail, lo, hi, name, issues):
    """Track complete transitions between guaranteed regions, including direct jumps."""

    def region(i):
        if signal[i] <= lo * rail[i]:
            return -1
        if signal[i] >= hi * rail[i]:
            return 1
        return 0

    last = region(0)
    if not last:
        issues.add(name + "_TRUNCATED")
    start = None
    result = []
    for i in range(1, len(times)):
        current = region(i)
        if current == last and start is None:
            continue
        if not last:
            last = current
            continue
        if start is None:
            start = i
        if not current:
            continue
        if current == last:
            issues.add(name + "_RECROSS")
        else:
            rising = last < 0
            t0 = crossing(times, signal, rail, start, lo if rising else hi)
            t1 = crossing(times, signal, rail, i, hi if rising else lo)
            # If one interval contains most of a transition, the apparent
            # speed may just be linear interpolation through a sample gap.
            if (
                i - start < 2
                or t1 <= t0
                or max(times[j] - times[j - 1] for j in range(start, i + 1)) > (t1 - t0) * 0.55
            ):
                issues.add(name + "_UNDERRESOLVED")
            result.append(Edge(rising, t0, t1, start, i))
        last = current
        start = None
    if start is not None or not last:
        issues.add(name + "_TRUNCATED")
    return result


def extreme(items, choose, scale):
    if not items:
        return None
    a, b = choose(items, key=lambda pair: pair[1] - pair[0])
    return {"value": (b - a) * scale, "from_s": a, "to_s": b, "count": len(items)}


def above(value, limit):
    return value > limit and not isclose(value, limit, rel_tol=1e-10)


def rail_metrics(times, values, limits, flags):
    lo, hi = min(values), max(values)
    if lo < limits["min_v"]:
        flags.add("VDD_LOW")
    if hi > limits["max_v"]:
        flags.add("VDD_HIGH")
    return {
        "min_v": lo,
        "max_v": hi,
        "min_at_s": times[values.index(lo)],
        "max_at_s": times[values.index(hi)],
        "peak_to_peak_mv": (hi - lo) * 1000,
        "drop_from_first_mv": (values[0] - lo) * 1000,
    }


def bus_metrics(times, signal, rail, name, issues, flags):
    events = edges(times, signal, rail, 0.3, 0.7, name, issues)
    result = {"min_v": min(signal), "max_v": max(signal)}
    for direction, key, limit in ((True, "rise", 1000), (False, "fall", 300)):
        spans = [(e.begin, e.end) for e in events if e.rising == direction]
        item = extreme(spans, max, 1e9)
        result[key + "_ns"] = item
        if not item:
            issues.add(name + "_MISSING_" + key.upper())
        elif above(item["value"], limit):
            flags.add(name + "_" + key.upper())
    # Screen each bounded plateau. A single good LOW cannot hide another
    # pulse which never reaches 0.4 V. This is not a loaded VOL measurement.
    for high in (True, False):
        spans = []
        levels = []
        for a, b in pairwise(events):
            if a.rising != high:
                continue
            spans.append((a.end, b.begin))
            if b.start_index - a.end_index < 2:
                issues.add(name + "_GLITCH")
            segment = signal[a.end_index : b.start_index]
            power = rail[a.end_index : b.start_index]
            if high:
                levels.append(max(segment))
                reached = any(v >= 0.75 * ref for v, ref in zip(segment, power))
            else:
                levels.append(min(segment))
                reached = any(v <= min(0.4, 0.25 * ref) for v, ref in zip(segment, power))
            if not reached:
                flags.add(name + "_LEVEL")
        key = "high" if high else "low"
        result["weakest_" + key + "_v"] = (min if high else max)(levels, default=None)
        if name == "SCL":
            item = extreme(spans, min, 1e6)
            result[key + "_us"] = item
            if not item:
                issues.add("SCL_MISSING_" + key.upper())
            elif above(4.0 if high else 4.7, item["value"]):
                flags.add("SCL_" + key.upper())
                if item["value"] < 0.05:
                    issues.add("SCL_GLITCH")
    if min(signal) > 0.4 or not any(v >= 0.75 * ref for v, ref in zip(signal, rail)):
        flags.add(name + "_LEVEL")
    if min(signal) < -0.3 or any(v - ref > 0.3 for v, ref in zip(signal, rail)):
        flags.add(name + "_EXCURSION")
    return result


def after(times, values, t):
    """Include the interpolated stable instant; do not extend a truncated trace."""
    i = bisect_left(times, t)
    if times[i] == t:
        return values[i:]
    a, b = times[i - 1 : i + 1]
    return [values[i - 1] + (values[i] - values[i - 1]) * (t - a) / (b - a), *values[i:]]


def reset_metrics(times, signal, rail, issues, flags):
    events = edges(times, signal, rail, 0.25, 0.75, "EN", issues)
    if signal[0] < 0.75 * rail[0] or signal[-1] < 0.75 * rail[-1]:
        issues.add("EN_TRUNCATED")
    lows = [(a.end, b.begin) for a, b in pairwise(events) if not a.rising]
    low = extreme(lows, min, 1e6)
    if not low:
        issues.add("RESET_MISSING")
        flags.add("RESET_LOW_WINDOW")
    elif above(50, low["value"]):
        flags.add("RESET_LOW_WINDOW")
    return {
        "min_en_v": min(signal),
        "low_us": low,
        "pulses": len(lows),
        "high_at_s": next((x.end for x in events if x.rising), None),
    }


def startup_metrics(mode, times, signal, rail, stable, limits, issues, flags):
    need(times[0] < stable < times[-1], "Stable time must be inside the captured interval")
    t = [stable] + times[bisect_left(times, stable) :]
    if t[1] == stable:
        t.pop(0)
    en = after(times, signal, stable)
    v = after(times, rail, stable)
    before = rail[: bisect_left(times, stable)]
    if not before or min(before) > 0.1 * limits["min_v"]:
        issues.add("START_MISSING")
    if mode == "restart":
        if before[0] < limits["min_v"]:
            issues.add("RESTART_MISSING")
        flags.add("OFF_RAIL_CLAMP_UNKNOWN")
    elif before[0] > 0.1 * limits["min_v"]:
        issues.add("NOT_COLD_START")
    excess = max(e - r for e, r in zip(signal, rail))
    if excess > 0.3 or min(signal) < -0.3:
        flags.add("EN_EXCURSION")
    # The low rail during the ramp is expected. Check abnormal excursions
    # separately so choosing a late stable time cannot mask them. On restart
    # exclude the initially powered interval from the early-release test.
    if min(before) < -0.3 or max(before) > limits["max_v"]:
        flags.add("VDD_BEFORE_STABLE")
    first = next((i for i, ref in enumerate(before) if ref <= 0.1 * limits["min_v"]), len(before))
    if en[0] < 0.75 * v[0] and any(
        before[i] >= limits["min_v"] and signal[i] >= 0.75 * before[i] for i in range(first, len(before))
    ):
        flags.add("EN_BEFORE_STABLE")
    supply = rail_metrics(t, v, limits, flags)
    if min(v) <= 0:
        issues.add("INVALID_REFERENCE")
        return supply, {"stable_s": stable, "en_at_stable_v": en[0], "max_en_above_supply_v": excess}
    events = edges(t, en, v, 0.25, 0.75, "EN", issues)
    at_low = en[0] <= 0.25 * v[0]
    at_high = en[0] >= 0.75 * v[0]
    rising = next((x for x in events if x.rising), None)
    if len(events) > 1 or (not at_low and events):
        flags.add("EN_REPEAT")
    low_end = rising.begin if at_low and rising else None
    low_us = (low_end - stable) * 1e6 if low_end is not None else (None if at_low else 0)
    if low_us is not None and above(50, low_us):
        flags.add("EN_LOW_WINDOW")
    if at_high:
        flags.add("EN_EARLY_HIGH")
    elif not rising or en[-1] < 0.75 * v[-1]:
        issues.add("EN_HIGH_MISSING")
    if len(t) < 6 or t[-1] - stable < 50e-6:
        issues.add("SHORT_AFTER_STABLE")
    return supply, {
        "stable_s": stable,
        "en_at_stable_v": en[0],
        "high_at_stable": at_high,
        "guaranteed_low_us": low_us,
        "low_end_s": low_end,
        "high_at_s": rising.end if rising else None,
        "max_en_above_supply_v": excess,
    }


def screen(mode, trace, nets, limits, stable=None):
    """nets maps each net to its simultaneous voltage samples on the reviewed PCB."""
    issues, flags = set(), set()
    t = trace.time
    rail = nets["VDD33"]
    sampling = trace.summary()
    sampling["required_max_step_s"] = STEP[mode]
    if sampling["max_step_s"] > STEP[mode] * 1.00001:
        issues.add("SAMPLE_GAP")
    if len(t) < 16:
        issues.add("TOO_FEW_SAMPLES")
    results = {}
    if mode in ("start", "restart"):
        supply, results["EN"] = startup_metrics(mode, t, nets["EN"], rail, stable, limits, issues, flags)
    else:
        supply = rail_metrics(t, rail, limits, flags)
        if mode == "rail":
            if t[-1] - t[0] < 1e-6:
                issues.add("SHORT_RAIL_WINDOW")
        elif min(rail) <= 0:
            issues.add("INVALID_REFERENCE")
        elif mode == "bus":
            for name in ("SCL", "SDA"):
                results[name] = bus_metrics(t, nets[name], rail, name, issues, flags)
        elif mode == "reset":
            if min(nets["EN"]) < -0.3 or any(v - ref > 0.3 for v, ref in zip(nets["EN"], rail)):
                flags.add("EN_EXCURSION")
            results["EN"] = reset_metrics(t, nets["EN"], rail, issues, flags)
    return {
        "sampling": sampling,
        "metrics": {"VDD33": supply, **results},
        "issues": sorted(issues),
        "flags": sorted(flags),
        "screening": "review" if flags else "insufficient" if issues else "within_window",
    }
