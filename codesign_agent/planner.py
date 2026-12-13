"""Versioned, deliberately narrow recipe from checked spec to real EDA parts."""

import json
import copy
from pathlib import Path
import re

from .spec import design_contract, validate
from .family import family_profile
from .interfaces import module_pin, output_caption, s3_uart, uart_nets


CATALOG = Path(__file__).with_name("catalog") / "esp32s3-n8r8.json"


class PlanningError(ValueError):
    pass


def build_plan(data):
    report = validate(data)
    if report["status"] != "spec_checks_passed":
        raise PlanningError("SPEC_GATE: " + ", ".join(sorted({item["code"] for item in report["findings"]})))
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if data["project"]["purpose"] != "design":
        raise PlanningError("SYNTHETIC_SPEC: real engineering generation rejects synthetic fixtures")
    if "expansion" in data:
        from .devkit import expansion
        return expansion(data)
    if data["project"]["mode"] != "hardware_only":
        raise PlanningError("UNSUPPORTED_MODE: schematic recipe implements hardware_only; firmware generation is not implemented")
    if any(data["constraints"].values()) or data["resources"]:
        raise PlanningError("UNSUPPORTED_CONSTRAINT: this recipe cannot satisfy mechanical/cost/resource requests")
    if len(data["components"]) != 2:
        return _pulldown_plan(data, catalog)
    facts = {fact["id"]: fact["value"] for fact in data["facts"]}
    controllers = [c for c in data["components"] if c["role"] == "controller"]
    headers = [c for c in data["components"] if c["role"] == "connector"]
    if len(controllers) != 1 or len(headers) != 1:
        raise PlanningError("UNSUPPORTED_TOPOLOGY: one controller and one connector are required")
    main, header = controllers[0], headers[0]
    model=facts[main["model_fact"]]
    family=family_profile(model)
    if family is None or facts[header["model_fact"]] != catalog["connector_model"]:
        raise PlanningError("UNSUPPORTED_MODEL: a reviewed PCB-antenna S3-WROOM-1 variant and pinned header are required")
    try:
        uart = s3_uart(data)
    except ValueError as exc:
        raise PlanningError(str(exc)) from exc
    if len(data["rails"]) != 1 or main["rail"] != data["rails"][0]["id"] or header["rail"] != main["rail"]:
        raise PlanningError("UNSUPPORTED_SUPPLY: one external regulated supply is supported")
    rail = data["rails"][0]
    voltage = facts[rail["voltage_fact"]]
    if voltage["min_v"] < catalog["supply_v"]["min_v"] or voltage["max_v"] > catalog["supply_v"]["max_v"]:
        raise PlanningError("MODULE_SUPPLY_RANGE: ESP32-S3-WROOM-1 requires 3.0 to 3.6 V")
    if facts[rail["capacity_ma_fact"]] < catalog["minimum_supply_capacity_ma"]:
        raise PlanningError("MODULE_SUPPLY_CAPACITY: external supply capability must be at least 500 mA")
    if facts[main["current_ma_fact"]] < catalog["minimum_supply_capacity_ma"] or facts[header["current_ma_fact"]] != 0:
        raise PlanningError("LOAD_SCOPE: reserve >=500 mA for module; IO header does not power any external load")
    for component in (main, header):
        interval = facts[component["supply_voltage_fact"]]
        if interval["min_v"] < 3.0 or interval["max_v"] > 3.6:
            raise PlanningError("MODEL_PARAMETER_MISMATCH: declared supply limits exceed pinned module recipe")
    pins = {pin["id"]: pin for pin in data["pins"]}
    selected, selected_headers, selected_pins = set(), set(), set()
    assignments = []
    if not 1 <= len(data["nets"]) <= 4:
        raise PlanningError("IO_COUNT: recipe supports 1 to 4 GPIO header connections")
    for net in data["nets"]:
        if net["kind"] != "signal" or len(net["pins"]) != 2:
            raise PlanningError("UNSUPPORTED_NET: recipe accepts only two-endpoint IO signals")
        ends = [pins[key] for key in net["pins"]]
        module_pins = [pin for pin in ends if pin["component"] == main["id"]]
        header_pins = [pin for pin in ends if pin["component"] == header["id"]]
        if len(module_pins) != 1 or len(header_pins) != 1:
            raise PlanningError("UNSUPPORTED_NET: connect a controller GPIO directly to a header contact")
        pin, contact = module_pins[0], header_pins[0]
        match = re.fullmatch(r"(?:GPIO|IO)([0-9]+)", pin["name"])
        if not match or pin["kind"] != "gpio" or pin["direction"] != "output":
            raise PlanningError("GPIO_SCOPE: only explicitly declared digital outputs are supported in this recipe")
        gpio = int(match.group(1))
        if gpio in family['variant']['unavailable_gpios']:
            raise PlanningError(f"PSRAM_PIN: GPIO{gpio} is occupied by Octal PSRAM on this exact model")
        if str(gpio) in catalog["reserved_gpio"]:
            raise PlanningError(f"RESERVED_PIN: GPIO{gpio}: {catalog['reserved_gpio'][str(gpio)]}")
        if gpio not in catalog["generic_gpio_allowlist"]:
            raise PlanningError(f"UNSUPPORTED_GPIO: GPIO{gpio}; current recipe allowlist is {catalog['generic_gpio_allowlist']}")
        if gpio in selected:
            raise PlanningError("GPIO_ALIAS_CONFLICT: IO/GPIO spelling aliases refer to the same physical pin")
        if contact["name"] not in ("1", "2", "3", "4") or contact["kind"] != "signal" or contact["direction"] != "passive":
            raise PlanningError("HEADER_PIN: passive contact 1..4 required")
        if contact["name"] in selected_headers:
            raise PlanningError("HEADER_ALIAS_CONFLICT: repeated header contact")
        signal_voltage = facts[pin["voltage_fact"]]
        if signal_voltage["min_v"] != 0 or signal_voltage["max_v"] != voltage["max_v"]:
            raise PlanningError("GPIO_VOLTAGE: declare the full digital envelope from 0 V to supply maximum")
        canonical_net = net["id"].upper()
        if canonical_net in {"VDD33", "GND", "EN", "BOOT", "UART_TX", "UART_RX"}:
            raise PlanningError("RESERVED_NET: input net collides with a fixed recipe network")
        if canonical_net in {item["net"] for item in assignments}:
            raise PlanningError("NET_ALIAS_CONFLICT: case-folded net names collide in the editor")
        selected.add(gpio)
        selected_headers.add(contact["name"])
        selected_pins.update(net["pins"])
        assignments.append({"spec_net": net["id"], "net": canonical_net, "gpio": gpio,
                            "module_pin": module_pin(family, "IO" + str(gpio)), "header_pin": contact["name"]})
    if selected_pins != set(pins):
        raise PlanningError("UNMAPPED_PINS: recipe cannot silently ignore extra declared pins")
    if {net for function in data["functions"] for net in function["nets"]} != {net["id"] for net in data["nets"]}:
        raise PlanningError("UNUSED_NET: every requested IO net must belong to a declared function")

    def part(designator, lcsc, x, y):
        return {"designator": designator, "lcsc_id": lcsc, "x": x, "y": y,
                "expected": catalog["parts"][lcsc]}

    module={'designator':'U1','lcsc_id':None,'model':model,'resolution':'runtime_required','x':350,'y':400,
            'expected':{'manufacturer_part':model,'pins':family['pin_map']}}
    parts = [module, part("J1", "C492403", 750, 320),
             part("J2", "C492403", 750, 470), part("J3", "C492403", 750, 620),
             part("R1", "C25804", 200, 650), part("R2", "C25804", 680, 220),
             part("C1", "C15850", 200, 220), part("C2", "C14663", 440, 220),
             part("C3", "C15849", 440, 650)]
    nets = {
        "VDD33": ["U1.2", "J1.1", "J3.1", "R1.1", "R2.1", "C1.1", "C2.1"],
        "GND": ["U1.1", "U1.40", "U1.41", "J1.2", "J3.2", "C1.2", "C2.2", "C3.2"],
        "EN": ["U1.3", "J1.3", "R1.2", "C3.1"],
        "BOOT": ["U1.27", "J1.4", "R2.2"],
        **uart_nets(uart),
    }
    for assignment in assignments:
        nets[assignment["net"]] = ["U1." + assignment["module_pin"], "J2." + assignment["header_pin"]]
    return {"plan_version": "0.2", "recipe": family['recipe'], "tested_cli": catalog["tested_cli"],
            'module_request':{'model':model,'family':family},
            'module_configuration':{'model':model,'target':'esp32s3','flash_kib':family['variant']['flash_kib'],
                'psram_kib':family['variant']['psram_kib'],'psram_bus':family['variant']['psram_bus'],
                'firmware_status':'not_generated'},
            "project": data["project"], "parts": parts, "nets": nets, "assignments": assignments,
            "uart": uart, "output_caption": output_caption(assignments),
            "supply": {"min_v": voltage["min_v"], "max_v": voltage["max_v"],
                       "capacity_ma": facts[rail["capacity_ma_fact"]]},
            "contract": design_contract(data), "sources": catalog["sources"],
            "unused_policy": "explicit NC only for unused module IO and unused J2 contacts; never power/EN/boot/UART",
            "limits": ["原理图接口原型，不是可直接生产的主控板。", "外接稳压电源；没有稳压器、USB口、ESD器件或自动下载电路。",
                       "EN 的 10k/1uF 与 10uF/100nF 供电去耦为参考值，仍需实板时序和供电测试。",
                       "无外部负载、电流驱动或上电默认状态验证；GPIO 不可用于直接驱动大电流负载。",
                       "器件库的引脚电气类型有 Undefined，DRC 不能替代独立引脚与电气规则。",
                       "未生成 PCB 或固件，未执行编译、射频/时序/实板验证。"]}


def _pulldown_plan(data, catalog):
    """Explicitly support one exact 10k pulldown per output, not arbitrary extras."""
    def reject(message):
        raise PlanningError("UNSUPPORTED_TOPOLOGY: " + message)

    facts = {f["id"]: f["value"] for f in data["facts"]}
    controllers = [c for c in data["components"] if c["role"] == "controller"]
    headers = [c for c in data["components"] if c["role"] == "connector"]
    resistors = [c for c in data["components"] if c["role"] == "peripheral"]
    if (data["spec_version"] != "0.2" or len(controllers) != 1 or len(headers) != 1
            or not 1 <= len(resistors) <= 4 or len(resistors) + 2 != len(data["components"])):
        reject("only a controller, header and 1-4 exact output pulldowns are supported")
    main, header = controllers[0], headers[0]
    if len(data["rails"]) != 1:
        reject("one external regulated rail required")
    rail = data["rails"][0]
    ground_nets = [n for n in data["nets"] if n["kind"] == "ground"]
    if len(ground_nets) != 1 or len(data["nets"]) != len(resistors) + 1:
        reject("one shared ground plus one signal per pulldown required")
    pins = {p["id"]: p for p in data["pins"]}
    ground = ground_nets[0]
    main_ground = [p for p in data["pins"] if p["component"] == main["id"] and p["kind"] == "ground"]
    if len(main_ground) != 1 or main_ground[0]["name"] != "40" or main_ground[0]["direction"] != "passive":
        reject("explicit controller physical ground pin 40 required")
    resistor_pins, mapping = set(), []
    for resistor in resistors:
        if (facts[resistor["model_fact"]] != "0603WAF1002T5E_C25804" or resistor["rail"] != rail["id"]
                or facts[resistor["current_ma_fact"]] < facts[rail["voltage_fact"]]["max_v"] / 10):
            reject("exact C25804 10k resistor and its worst-case current budget required")
        ends = [p for p in data["pins"] if p["component"] == resistor["id"]]
        if len(ends) != 2 or {p["name"] for p in ends} != {"1", "2"} or any(p["direction"] != "passive" for p in ends):
            reject("two passive resistor endpoints required")
        signal = next(p for p in ends if p["name"] == "1")
        earth = next(p for p in ends if p["name"] == "2")
        if signal["kind"] != "signal" or earth["kind"] != "ground" or earth["id"] not in ground["pins"]:
            reject("resistor pin 1 must be signal and pin 2 shared ground")
        matches = [n for n in data["nets"] if n["kind"] == "signal" and signal["id"] in n["pins"]]
        if len(matches) != 1 or len(matches[0]["pins"]) != 3:
            reject("pulldown must join exactly one controller/header signal")
        mapping.append((resistor, signal, earth, matches[0]))
        resistor_pins.update(p["id"] for p in ends)
    if len({n["id"] for _, _, _, n in mapping}) != len(resistors):
        reject("one pulldown per output required")
    if set(ground["pins"]) != {main_ground[0]["id"]} | {p["id"] for _, _, p, _ in mapping}:
        reject("ground net contains unsupported endpoints")
    # This projection is only for the checked base circuit. The returned plan
    # retains the full original contract and explicitly adds every removed part/net.
    base = copy.deepcopy(data)
    extra_ids = {r["id"] for r in resistors}
    base["components"] = [c for c in base["components"] if c["id"] not in extra_ids]
    removed_pins = resistor_pins | {main_ground[0]["id"]}
    base["pins"] = [p for p in base["pins"] if p["id"] not in removed_pins]
    base["nets"] = [n for n in base["nets"] if n["id"] != ground["id"]]
    for net in base["nets"]:
        net["pins"] = [p for p in net["pins"] if p not in resistor_pins]
    for function in base["functions"]:
        function["components"] = [c for c in function["components"] if c not in extra_ids]
        function["nets"] = [n for n in function["nets"] if n != ground["id"]]
    base["workflow"]["locked_components"] = [c for c in base["workflow"]["locked_components"] if c not in extra_ids]
    if not base["workflow"]["locked_components"]:
        base["workflow"]["entry"] = "product_goal"  # Internal projection only; full contract remains unchanged.
    # The complete spec (including lock sources) was checked before this projection.
    base.pop("endpoint_locks", None)
    plan = build_plan(base)
    plan["contract"] = design_contract(data)
    plan["recipe"] += "+10k-pulldowns-v0.1"
    plan["pulldowns"] = []
    plan["pulldown_ground_spec_net"] = ground["id"]
    for i, (resistor, _, _, net) in enumerate(sorted(mapping, key=lambda item: item[3]["id"])):
        designator = "R" + str(i + 3)
        plan["parts"].append({"designator": designator, "lcsc_id": "C25804", "x": 1050, "y": 630 - i * 105,
                              "expected": catalog["parts"]["C25804"]})
        plan["nets"][net["id"].upper()].append(designator + ".1")
        plan["nets"]["GND"].append(designator + ".2")
        plan["pulldowns"].append({"component": resistor["id"], "designator": designator,
                                  "net": net["id"].upper(), "resistance_ohm": 10000})
    plan["limits"].append("输出增加 10k 下拉以偏置复位期间的高阻引脚；完整上下电波形和外部负载仍须实板验证。")
    return plan
