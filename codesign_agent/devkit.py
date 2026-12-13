"""One reviewed purchased-board + custom I²C expansion. No controller on the daughterboard."""

from pathlib import Path

from .production import need, read_json

PROFILE = Path(__file__).with_name("catalog") / "devkit-lm75b.json"
RECIPE = "devkitc-lm75b-v1"
PARTS = {
    "U1": ("sensor", "C34565", 675, 485),
    "J1": ("socket", "C492403", 315, 485),
    "R1": ("pull_sda", "C23162", 470, 640),
    "R2": ("pull_scl", "C23162", 720, 640),
    "C1": ("bypass", "C14663", 955, 485),
}


def bus_limits(*, supply, budget_ma, capacitance_pf, frequency_hz, pull_up, tolerance_pct):
    """Standard-mode, same rail, one resistor per line. Design envelope, not measurements."""
    need(
        isinstance(supply, dict)
        and set(supply) == {"min_v", "max_v"}
        and all(type(x) in (float, int) for x in supply.values())
        and type(budget_ma) in (float, int)
        and 0 < budget_ma <= 1000,
        "Invalid 3V3 or load budget",
    )
    lo, hi = supply["min_v"], supply["max_v"]
    need(3.0 <= lo <= hi <= 3.6, "3V3 rail outside controller/sensor intersection")
    need(type(frequency_hz) is int and 20 <= frequency_hz <= 100000, "Standard-mode frequency")
    need(type(capacitance_pf) in (float, int) and 22 <= capacitance_pf <= 400, "Line capacitance budget")
    need(
        type(pull_up) in (float, int)
        and 0 < pull_up <= 1e6
        and type(tolerance_pct) in (float, int)
        and 0 <= tolerance_pct < 100,
        "Pull-up value/tolerance",
    )
    low_r, high_r = (pull_up * (1 + sign * tolerance_pct / 100) for sign in (-1, 1))
    rise_ns = 0.8473 * high_r * capacitance_pf * 0.001
    sink_ma = (hi - 0.4) * 1000 / low_r
    worst_ma = hi * 1000 / low_r
    # 300 uA active device allowance + both lines LOW. No claim of available LDO headroom.
    total = 0.300 + 2 * worst_ma
    need(sink_ma <= 3 and worst_ma <= 3, "Pull-up sink current exceeds 3 mA")
    need(rise_ns <= 1000, "I2C rise time exceeds 1000 ns")
    need(total <= budget_ma, "Expansion power allocation exceeded")
    # Conservative common-rail high bound with 12 uA allocated leakage.
    high_margin = lo - 12e-6 * high_r - 0.75 * hi
    low_margin = 0.25 * lo - 0.4
    need(min(high_margin, low_margin) > 0, "I2C threshold margin")
    return {
        "r_min_ohm": low_r,
        "r_max_ohm": high_r,
        "rise_30_70_ns": round(rise_ns, 4),
        "sink_at_vol_0_4_ma": round(sink_ma, 6),
        "both_low_plus_sensor_ma": round(total, 6),
        "high_margin_v": round(high_margin, 6),
        "sensor_low_margin_v": round(low_margin, 6),
        "limits": [
            "Declared pF, rail, leakage and load envelope; not an LDO or transient measurement.",
            "Measure rise/fall, LOW/HIGH widths, setup/hold, sink VOL, cable and loaded 3V3 on hardware.",
        ],
    }


def connections(a0):
    return {
        "VDD33": ["J1.1", "U1.8", "R1.1", "R2.1", "C1.1"] + (["U1.7"] if a0 else []),
        "GND": ["J1.4", "U1.4", "U1.5", "U1.6", "C1.2"] + ([] if a0 else ["U1.7"]),
        "SDA": ["J1.2", "U1.1", "R1.2"],
        "SCL": ["J1.3", "U1.2", "R2.2"],
    }


def annotations(kit, address, length):
    """Assembly facts must follow the generated schematic and its later checks."""
    pins = kit["harness"]
    labels = ["3V3" if p["net"] == "VDD33" else p["net"] for p in (pins[str(n)] for n in range(1, 5))]
    descriptions = [
        f"{pins[str(i)]['devkit']} -> {label}"
        + (f" (IO{pins[str(i)]['gpio']})" if "gpio" in pins[str(i)] else "")
        for i, label in enumerate(labels, 1)
    ]
    return [
        ["LM75B  /  I2C TEMPERATURE EXPANSION     3V3 ONLY     100 kHz", 140, 750],
        ["J1: " + "  ".join(f"{i}={v}" for i, v in enumerate(labels, 1)), 165, 545],
        [address, 555, 545],
        ["R1/R2  4.7k to 3V3  /  open-drain", 440, 705],
        ["C1: at U1.8", 920, 545],
        [f"{kit['controller']} {kit['revision']}  /  USB-UART power only", 155, 355],
        ["   ".join(descriptions), 155, 315],
        [f"Separate {length} mm harness. No 5V. OS unused.", 155, 275],
    ]


def expansion(data):
    """Check all contacts incl. power, physical address straps, shared bus and assembly."""
    catalog = read_json(PROFILE)
    facts = {f["id"]: f for f in data["facts"]}

    def value(key):
        need(key in facts and facts[key]["status"] == "confirmed", "Unresolved design input: " + key)
        return facts[key]["value"]

    def integer(key):
        v = value(key)
        need(type(v) is int, "Expected integer: " + key)
        return v

    need(data["expansion"] == RECIPE == catalog["recipe"], "Unsupported expansion recipe")
    need(
        data["constraints"] == {"mechanical_fact": None, "cost_fact": None} and not data["resources"],
        "Additional mechanical, cost or resource requirements need separate adaptation",
    )
    need(
        value("board_revision") == catalog["revision"]
        and value("power_input") == "usb_uart_only"
        and integer("flash_mib") == 16
        and integer("psram_mib") == 8
        and value("memory") == catalog["memory"],
        "Wrong purchased board revision, memory or power path",
    )
    need(
        0 < integer("cable_mm") <= 100 and value("harness") == catalog["harness"],
        "Unverified cable length or purchased-board contacts",
    )
    gpios = [r["gpio"] for r in value("harness").values() if "gpio" in r]
    need(
        all(type(n) is int for n in gpios)
        and sorted(gpios) == [8, 9]
        and set(gpios).isdisjoint(set().union(*catalog["reserved"].values())),
        "I2C pins conflict with reserved development-board resources",
    )
    need(
        value("signalling") == "open_drain"
        and value("internal_pullups") is False
        and value("external_pullups") == []
        and value("other_controllers") == [],
        "Requires one open-drain controller, no unbudgeted pull-ups",
    )
    a0 = integer("a0")
    address = integer("address_7bit")
    need(
        a0 in (0, 1) and integer("a1") == integer("a2") == 0 and address == 0x48 + a0,
        "LM75B 7-bit address differs from straps",
    )
    occupied = value("reserved_addresses")
    need(
        isinstance(occupied, list)
        and all(type(n) is int and 8 <= n <= 0x77 for n in occupied)
        and len(set(occupied)) == len(occupied)
        and address not in occupied,
        "I2C address collision/reservation",
    )
    rail = data["rails"]
    need(
        len(rail) == 1
        and rail[0]["id"] == "expansion"
        and value(rail[0]["voltage_fact"]) == {"min_v": 3.2, "max_v": 3.4},
        "Unsupported daughterboard rail",
    )
    vcc = value(rail[0]["voltage_fact"])
    frequency = integer("frequency_hz")
    capacitance = integer("line_pf")
    resistance = integer("pullup_ohm")
    tolerance = integer("tolerance_pct")
    current = value(rail[0]["capacity_ma_fact"])
    limits = bus_limits(
        supply=vcc,
        budget_ma=current,
        capacitance_pf=capacitance,
        frequency_hz=frequency,
        pull_up=resistance,
        tolerance_pct=tolerance,
    )
    need(
        frequency == 100000
        and resistance == 4700
        and tolerance == 1
        and current == 3
        and integer("bypass_nf") == 100
        and integer("sample_ms") == 1000
        and integer("settle_ms") == 250,
        "Unsupported timing, pull-up, bypass or current allocation",
    )
    parts, nets = [], connections(a0)
    expected_parts = {"kit": ("controller", catalog["controller"], 0)}
    ref_to_id = {}
    for ref, (cid, code, x, y) in PARTS.items():
        ref_to_id[ref] = cid
        d = catalog["parts"][code]
        parts.append({"designator": ref, "x": x, "y": y, "lcsc_id": code, "expected": d})
        expected_parts[cid] = (
            "connector" if ref == "J1" else "peripheral",
            d["manufacturer_part"],
            {"R": 0.74, "U": 0.3}.get(ref[0], 0),
        )
    need(
        all(type(value(c["current_ma_fact"])) in (float, int) for c in data["components"]),
        "Expansion currents must be numeric",
    )
    need(
        {c["id"]: (c["role"], value(c["model_fact"]), value(c["current_ma_fact"])) for c in data["components"]}
        == expected_parts,
        "Expansion BOM, purchased SKU or current allocation",
    )
    need(
        all(
            c["rail"] == "expansion"
            and value(c["supply_voltage_fact"])
            == ({"min_v": 2.8, "max_v": 5.5} if c["id"] == "sensor" else {"min_v": 3.0, "max_v": 3.6})
            for c in data["components"]
        ),
        "Device supply constraint differs",
    )
    need(
        {"kit", "socket", "sensor"} <= set(data["workflow"]["locked_components"]),
        "Locked purchased board, connector and LM75B required",
    )
    labels = {"VDD33": "power", "GND": "ground", "SDA": "signal", "SCL": "signal"}
    pins = {p["id"]: p for p in data["pins"]}
    expected = {}
    for net, ends in nets.items():
        expected[net] = set()
        for end in ends:
            ref, number = end.split(".")
            direction = {"U1.1": "inout", "U1.2": "input"}.get(end, "passive")
            expected[net].add((ref_to_id[ref], number, labels[net], direction))
    for row in catalog["harness"].values():
        net = row["net"]
        expected[net].add(
            (
                "kit",
                row["devkit"],
                "gpio" if "gpio" in row else labels[net],
                "inout" if "gpio" in row else "passive",
            )
        )
    actual = {}
    for net in data["nets"]:
        k = net["id"]
        need(labels.get(k) == net["kind"], "Unexpected expansion net")
        members = [pins[n] for n in net["pins"]]
        actual[k] = {(p["component"], p["name"], p["kind"], p["direction"]) for p in members}
        envelope = (
            {"min_v": 0, "max_v": 0} if k == "GND" else (vcc if k == "VDD33" else {"min_v": 0, "max_v": 3.4})
        )
        need(all(value(p["voltage_fact"]) == envelope for p in members), "Wrong pin voltage declaration")
    need(
        actual == expected and sum(map(len, expected.values())) == len(pins),
        "Physical I2C, header, address straps, power or pull-up mismatch",
    )
    need(
        len(data["interface_bindings"]) == 2
        and {(b["symbol"], b["net"], pins[b["controller_pin"]]["name"]) for b in data["interface_bindings"]}
        == {("I2C_SDA", "SDA", "J1.12"), ("I2C_SCL", "SCL", "J1.15")},
        "Wrong I2C bindings",
    )
    need(
        len(data["functions"]) == 1
        and set(data["functions"][0]["nets"]) == set(expected)
        and set(data["functions"][0]["components"]) == set(expected_parts),
        "Incomplete expansion function coverage",
    )
    caption = f"U1: LM75BD,118 / 7-bit 0x{address:02X} / A2:A1:A0 = 00{a0}"
    return {
        "recipe": RECIPE,
        "tested_cli": catalog["tested_cli"],
        "parts": parts,
        "nets": nets,
        "annotations": annotations(catalog, caption, integer("cable_mm")),
        "purchased": {k: v for k, v in catalog.items() if k not in ("recipe", "parts", "tested_cli")},
        "pin_nets": {"7": "VDD33" if a0 else "GND"},
        "i2c": {
            "sda": 8,
            "scl": 9,
            "address": address,
            "frequency_hz": frequency,
            "line_pf": capacitance,
            "sample_ms": 1000,
            "settle_ms": 250,
            "pull_ohm": resistance,
            "internal_pullups": False,
            "budget": limits,
        },
        "output_caption": caption,
        "limits": [
            "Expansion only; purchased board, cable and loaded 3V3 require inspection.",
            "Prototype, not approval for manufacture, user acceptance or hardware qualification.",
        ],
    }
