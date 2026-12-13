"""Small, explicit, simultaneous voltage trace format. Never guess units or wiring."""

import csv
import io
import math
import re
from dataclasses import dataclass

from .production import need

MAX_BYTES = 16_000_000
MAX_SAMPLES = 250_000
TIME = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9}
VOLT = {"V": 1.0, "mV": 1e-3}
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?")
CHANNEL = re.compile(r"[A-Za-z][A-Za-z0-9]{0,15}")


@dataclass
class Trace:
    time: list
    channels: dict
    units: dict

    def summary(self):
        delta = [b - a for a, b in zip(self.time, self.time[1:])]
        return {
            "samples": len(self.time),
            "first_s": self.time[0],
            "last_s": self.time[-1],
            "min_step_s": min(delta),
            "max_step_s": max(delta),
            "units": self.units,
        }


def columns(rows):
    header = [s.strip() for s in next(rows, [])]
    need(2 <= len(header) <= 5, "Expected time and 1..4 simultaneous channels")
    if header[0].lower() == "time":
        names = header
        units = [s.strip() for s in next(rows, [])]
        need(len(units) == len(names), "Missing or incomplete units row")
    else:
        need(all("_" in h for h in header), "Use time_s,CH1_V,... or a separate units row")
        names, units = map(list, zip(*(h.rsplit("_", 1) for h in header)))
    units = [u.replace("µ", "u").replace("μ", "u") for u in units]
    need(
        names[0].lower() == "time" and units[0] in TIME and all(u in VOLT for u in units[1:]),
        "Expected time (s, ms, us or ns) followed by voltages (V or mV)",
    )
    names[0] = "time"
    need(
        len({n.casefold() for n in names}) == len(names) and all(CHANNEL.fullmatch(n) for n in names[1:]),
        "Missing, duplicate or invalid channel name",
    )
    return dict(zip(names, units, strict=True)), [TIME[units[0]], *(VOLT[u] for u in units[1:])]


def decimal(cell, factor, line):
    value = cell.strip()
    need(len(value) <= 40 and NUMBER.fullmatch(value), f"Invalid decimal on line {line}")
    num = float(value) * factor
    need(math.isfinite(num) and abs(num) <= 100, f"Out of recording range on line {line}")
    need(
        num != 0 or not any(c in "123456789" for c in value.lower().split("e")[0]),
        f"Numeric underflow on line {line}",
    )
    return num


def parse(raw):
    need(0 < len(raw) <= MAX_BYTES, "Empty or oversized capture")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    try:
        units, factors = columns(rows)
        data = {name: [] for name in units}
        times = data.pop("time")
        for row in rows:
            i = rows.line_num
            need(len(times) < MAX_SAMPLES, "Too many samples")
            need(len(row) == len(units), f"Missing or extra sample on line {i}")
            t = decimal(row[0], factors[0], i)
            need(not times or t > times[-1], f"Time must strictly increase on line {i}")
            times.append(t)
            for column, cell, factor in zip(data.values(), row[1:], factors[1:], strict=True):
                column.append(decimal(cell, factor, i))
    except csv.Error as error:
        raise ValueError(f"Malformed CSV: {error}") from error
    need(len(times) >= 2, "Need at least two samples")
    return Trace(times, data, units)
