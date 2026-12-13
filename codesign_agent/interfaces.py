"""Translate shared signals to explicit physical pins; never infer a package pin from a GPIO number."""
from .family import family_profile


def resolved_bindings(spec):
    """Stable logical identities with the actual pin and all connected endpoints."""
    pins = {row["id"]: row for row in spec["pins"]}
    nets = {row["id"]: row for row in spec["nets"]}
    result = {}
    for binding in spec["interface_bindings"]:
        source = pins[binding["controller_pin"]]
        endpoints = [pins[key] for key in nets[binding["net"]]["pins"]]
        result[binding["symbol"]] = {
            "net": binding["net"], "controller_pin": source["id"], "component": source["component"],
            "physical_pin": source["name"], "direction": source["direction"],
            "contacts": sorted(({"component": p["component"], "pin": p["name"],
                                 "direction": p["direction"], "kind": p["kind"]} for p in endpoints),
                               key=lambda contact: (contact["component"], contact["pin"])),
        }
    return result


def external_connections(spec):
    """Protect the outside of a locked connector, independently of internal GPIO allocation."""
    locked = set(spec["workflow"]["locked_components"])
    headers = {c["id"] for c in spec["components"] if c["id"] in locked and c["role"] == "connector"}
    symbols = {}
    for symbol, row in resolved_bindings(spec).items():
        symbols.setdefault(row["net"], []).append([symbol, row["direction"]])
    membership = {pin: net for net in spec["nets"] for pin in net["pins"]}
    result = {}
    for pin in spec["pins"]:
        if pin["component"] not in headers:
            continue
        net = membership.get(pin["id"], {})
        result[(pin["component"], pin["name"])] = {
            "net": net.get("id"), "kind": pin["kind"], "direction": pin["direction"],
            "signals": sorted(symbols.get(net.get("id"), []))}
    return result


def matches_lock(lock, bindings):
    signal = bindings.get(lock["symbol"])
    return bool(signal and signal["net"] == lock["net"] and signal["direction"] == lock["direction"]
                and any(p["component"] == lock["component"] and p["pin"] == lock["pin"]
                        for p in signal["contacts"]))


# ESP32-S3-WROOM-1 datasheet, pin descriptions (v1.8 p.11).
# This is a fixed UART0 connector recipe, not a restriction on the MCU's GPIO matrix.
S3_UART0 = (
    ("uart_tx_gpio", "UART_TX", 43, "TXD0", "output", "J3.3"),
    ("uart_rx_gpio", "UART_RX", 44, "RXD0", "input", "J3.4"),
)


def module_pin(family, alias):
    numbers = [number for number, name in family["pin_map"].items() if name == alias]
    if len(numbers) != 1:
        raise ValueError(f"PIN_MAPPING: expected one physical pin for {alias}, got {numbers}")
    return numbers[0]


def s3_uart(spec, *, required=False):
    """Resolve both UART signals and optional baud, enforcing the fixed J3 circuit."""
    facts = {f["id"]: f for f in spec["facts"]}
    controller = next(c for c in spec["components"] if c["role"] == "controller")
    model = facts[controller["model_fact"]]["value"]
    family = family_profile(model)
    if not family:
        raise ValueError("UART_PROFILE: no reviewed S3-WROOM-1 pin map for " + str(model))
    keys = {"uart_tx_gpio", "uart_rx_gpio", "uart_baud"}
    declared = facts.keys() & keys
    if (required or declared) and declared != keys:
        raise ValueError("UART_INCOMPLETE: missing " + ", ".join(sorted(keys - declared)))
    if any(facts[k]["status"] != "confirmed" or type(facts[k]["value"]) is not int
           or not facts[k]["sources"] for k in declared):
        raise ValueError("UART_FACT: confirmed integer values and sources required")
    baud = facts["uart_baud"]["value"] if declared else None
    if baud is not None and baud <= 0:
        raise ValueError("UART_BAUD: positive bit rate required")
    signals = []
    for key, net, gpio, alias, direction, peer in S3_UART0:
        if declared and facts[key]["value"] != gpio:
            raise ValueError(f"UART_PIN_MISMATCH: {key}={facts[key]['value']}, "
                             f"fixed {peer} requires {alias}/GPIO{gpio}")
        signals.append(dict(gpio_fact=key, net=net, gpio=gpio, alias=alias, direction=direction,
                            module_pin=module_pin(family, alias), peer=peer))
    return {"model": model, "baud": baud, "signals": signals}


def uart_nets(uart):
    return {s["net"]: ["U1." + s["module_pin"], s["peer"]] for s in uart["signals"]}


def verify_uart_export(uart, netlist):
    """Check pin number, alias and both ends, including unexpected third connections."""
    endpoints = {}
    devices = {}
    for component in netlist["components"].values():
        ref = component["props"]["Designator"]
        if ref in devices:
            raise ValueError("Duplicate EDA designator: " + ref)
        devices[ref] = component["props"]
        for pin in component["pinInfoMap"].values():
            name = ref + "." + pin["number"]
            if name in endpoints:
                raise ValueError("Duplicate physical endpoint: " + name)
            endpoints[name] = pin
    if devices.get("U1", {}).get("Manufacturer Part") != uart["model"]:
        raise ValueError("UART module identity differs")
    for s in uart["signals"]:
        source = "U1." + s["module_pin"]
        actual = {name for name, pin in endpoints.items() if pin["net"] == s["net"]}
        if actual != {source, s["peer"]} or endpoints[source]["name"] != s["alias"]:
            raise ValueError("UART net or physical pin mismatch: " + s["net"])


def output_caption(assignments):
    contacts = {a["header_pin"]: "IO" + str(a["gpio"]) for a in assignments}
    return "J2: " + " / ".join(str(i) + "=" + contacts.get(str(i), "NC") for i in range(1, 5))
