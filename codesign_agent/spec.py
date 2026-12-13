"""Validate a declared design contract without guessing missing hardware facts.

This checker verifies internal consistency, not the truth of external evidence,
chip-specific constraints, circuit performance, or implementation completeness.
"""

from collections import defaultdict
import math
import re


MODES = ("hardware_only", "adapt_firmware", "codesign")
STATUSES = ("confirmed", "proposed", "unknown")
SOURCE_KINDS = ("requirement", "datasheet", "measurement", "reference", "test_fixture")
ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
LIMITS = [
    "仅校验输入声明之间的一致性；未独立核实型号、参数与证据来源。",
    "未校验具体 ESP32-S3 模组的引脚可用性、启动脚、复用功能及外设时序。",
    "电压检查为声明区间的保守包含检查；不替代 VIH/VIL、绝对最大值或电平转换设计。",
    "电流与资源检查只使用输入列出的预算；未分析浪涌、温升、噪声或遗漏负载。",
    "未执行器件支持库匹配、EDA 工程生成、ERC/DRC、固件生成/编译或实板测试。",
]


def validate_shape(data):
    """Return structural errors before semantic checks can dereference values."""
    errors = []

    def error(path, message):
        errors.append({"code": "STRUCTURE", "path": path, "message": message,
                       "severity": "error", "action": "修正规格格式后重新校验。"})

    def obj(value, path, fields):
        if not isinstance(value, dict):
            error(path, "需要对象。")
            return False
        for key in sorted(value.keys() - fields.keys()):
            error(path + "/" + key, "未知字段。")
        for key, rule in fields.items():
            at = path + "/" + key
            if key not in value:
                error(at, "缺少字段；未知参数请使用 unknown fact。")
            else:
                rule(value[key], at)
        return True

    def string(value, path):
        if not isinstance(value, str) or not value.strip():
            error(path, "需要非空字符串。")

    def identifier(value, path):
        if not isinstance(value, str) or not ID.fullmatch(value):
            error(path, "ID 需以字母开头，只包含字母、数字、下划线或短横线。")

    def enum(*choices):
        def check(value, path):
            if value not in choices:
                error(path, "允许值：" + ", ".join(choices))
        return check

    def nullable(rule):
        def check(value, path):
            if value is not None:
                rule(value, path)
        return check

    def array(rule):
        def check(value, path):
            if not isinstance(value, list):
                error(path, "需要数组。")
                return
            for index, item in enumerate(value):
                rule(item, path + "/" + str(index))
        return check

    def record(fields):
        return lambda value, path: obj(value, path, fields)

    def json_value(value, path):
        if isinstance(value, float) and not math.isfinite(value):
            error(path, "数值必须有限。")
        elif isinstance(value, dict):
            for key, item in value.items():
                json_value(item, path + "/" + key)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                json_value(item, path + "/" + str(index))

    def boolean(value, path):
        if type(value) is not bool:
            error(path, "需要布尔值。")

    bus = isinstance(data, dict) and data.get("spec_version") == "0.2" and "expansion" in data
    bidirectional = ("inout",) if bus else ()
    fact_ref = identifier
    binding = record({"symbol": string, "net": identifier, "controller_pin": identifier})
    fields = {
        "spec_version": enum("0.1", "0.2"),
        "project": record({"id": identifier, "title": string, "mode": enum(*MODES),
                           "purpose": enum("design", "test_fixture")}),
        "sources": array(record({"id": identifier, "kind": enum(*SOURCE_KINDS), "description": string})),
        "facts": array(record({"id": identifier, "status": enum(*STATUSES), "value": json_value,
                               "sources": array(identifier), "question": nullable(string)})),
        "components": array(record({"id": identifier, "role": enum("controller", "peripheral", "driver", "connector"),
                                    "model_fact": fact_ref, "rail": identifier, "current_ma_fact": fact_ref,
                                    "supply_voltage_fact": fact_ref})),
        "rails": array(record({"id": identifier, "voltage_fact": fact_ref, "capacity_ma_fact": fact_ref})),
        "pins": array(record({"id": identifier, "component": identifier, "name": string,
                              "kind": enum("gpio", "signal", "power", "ground"),
                              "direction": enum("input", "output", "passive", *bidirectional), "voltage_fact": fact_ref})),
        "nets": array(record({"id": identifier, "kind": enum("signal", "power", "ground"), "pins": array(identifier)})),
        "resources": array(record({"id": identifier, "capacity_fact": fact_ref,
                                   "claims": array(record({"component": identifier, "units_fact": fact_ref}))})),
        "functions": array(record({"id": identifier, "description": string, "components": array(identifier),
                                   "nets": array(identifier), "behavior_fact": fact_ref,
                                   "failure_fact": fact_ref, "acceptance_fact": fact_ref})),
        "constraints": record({"mechanical_fact": nullable(fact_ref), "cost_fact": nullable(fact_ref)}),
        "firmware": nullable(record({"framework_fact": fact_ref, "reference_source": nullable(identifier),
                                     "bindings": array(record({"symbol": string, "net": identifier,
                                                               "controller_pin": identifier}))})),
    }
    if isinstance(data, dict) and data.get("spec_version") == "0.2":
        fields["workflow"] = record({
            "entry": enum("existing_hardware", "product_goal", "mixed"),
            "locked_components": array(identifier),
            "generate_firmware": nullable(boolean),
            "reference_source": nullable(identifier),
            "reference_modification": nullable(enum("allowed", "forbidden", "unspecified")),
        })
        fields["interface_bindings"] = array(binding)
        if bus:
            fields["expansion"] = enum("devkitc-lm75b-v1")
        if "endpoint_locks" in data:
            fields["endpoint_locks"] = array(record({
                "component": identifier, "pin": string, "net": identifier, "symbol": identifier,
                "direction": enum("input", "output", *bidirectional), "source": identifier,
            }))
        fields["firmware"] = nullable(record({"framework_fact": fact_ref}))
    obj(data, "", fields)
    return errors


def validate(data):
    findings = validate_shape(data)
    checks_not_run = {name: "not_run" for name in (
        "part_support", "eda", "schematic_drc", "pcb_drc", "format", "firmware_build", "hardware_test")}

    def result():
        errors = sum(f["severity"] == "error" for f in findings)
        blockers = sum(f["severity"] == "blocker" for f in findings)
        project = data.get("project") if isinstance(data, dict) else None
        project = ({key: value for key, value in project.items()
                    if key in ("id", "title", "mode", "purpose") and isinstance(value, str)}
                   if isinstance(project, dict) else None)
        return {"report_version": "0.1", "project": project,
                "status": "invalid" if errors else "blocked" if blockers else "spec_checks_passed",
                "counts": {"errors": errors, "blockers": blockers}, "findings": findings,
                "checks": {"spec_consistency": "failed" if errors or blockers else "passed", **checks_not_run},
                "limits": LIMITS}

    if findings:
        return result()

    def add(code, path, message, action, severity="error"):
        findings.append({"code": code, "path": path, "message": message, "action": action, "severity": severity})

    indexes = {}
    for collection in ("sources", "facts", "components", "rails", "pins", "nets", "resources", "functions"):
        table = {}
        for index, item in enumerate(data[collection]):
            if item["id"] in table:
                add("DUPLICATE_ID", f"/{collection}/{index}/id", "重复 ID：" + item["id"], "在本集合内使用唯一 ID。")
            else:
                table[item["id"]] = item
        indexes[collection] = table

    def ref(collection, key, path):
        value = indexes[collection].get(key)
        if value is None:
            add("MISSING_REFERENCE", path, f"{collection} 中不存在 {key}。", "提供被引用的对象或修正引用。")
        return value

    def unique_refs(values, collection, path):
        for index, value in enumerate(values):
            ref(collection, value, f"{path}/{index}")
        if len(values) != len(set(values)):
            add("DUPLICATE_REFERENCE", path, "列表含重复引用。", "删除重复条目，避免重复预算或错误连接。")

    for index, fact in enumerate(data["facts"]):
        path = f"/facts/{index}"
        unique_refs(fact["sources"], "sources", path + "/sources")
        if fact["status"] == "unknown":
            if fact["value"] is not None:
                add("UNKNOWN_HAS_VALUE", path + "/value", "unknown 事实必须保留 null。", "移除猜测值，或改为 proposed 并等待确认。")
            if not fact["question"]:
                add("MISSING_QUESTION", path + "/question", "未知项没有确认方法。", "写明需要补充的资料或测量方法。")
        elif fact["value"] is None or fact["value"] == "":
            add("MISSING_VALUE", path + "/value", "非 unknown 事实缺少值。", "补充值，或明确标记 unknown。")
        if fact["status"] == "confirmed" and not fact["sources"]:
            add("MISSING_EVIDENCE", path + "/sources", "已确认事实没有来源。", "记录资料、测量或需求来源。")
        if data["project"]["purpose"] == "design" and any(
                indexes["sources"].get(source, {}).get("kind") == "test_fixture" for source in fact["sources"]):
            add("FIXTURE_IN_DESIGN", path + "/sources", "实际设计引用了合成测试数据。", "使用真实规格资料，合成示例不能作为器件依据。")

    def fact_value(key, path, kind):
        fact = ref("facts", key, path)
        if fact is None:
            return None
        if fact["status"] != "confirmed":
            add("UNRESOLVED_FACT", path, f"{key} 状态为 {fact['status']}，不能作为已确认设计输入。",
                fact["question"] or "补充来源并明确确认该参数。", "blocker")
            return None
        value = fact["value"]
        valid = False
        if kind == "text":
            valid = isinstance(value, str) and bool(value.strip())
        elif kind == "number":
            valid = (type(value) in (int, float) and 0 <= value <= 1e12
                     and (isinstance(value, int) or math.isfinite(value)))
        elif kind == "voltage":
            valid = (isinstance(value, dict) and set(value) == {"min_v", "max_v"}
                     and all(type(n) in (int, float) and 0 <= n <= 1e12
                             and (isinstance(n, int) or math.isfinite(n)) for n in value.values())
                     and value["min_v"] <= value["max_v"])
        if not valid:
            add("FACT_TYPE", path, f"{key} 的值不符合 {kind} 参数格式。", "提供非空文本、0 到 1e12 的有限数值，或符合该范围的 min_v/max_v 区间。")
            return None
        return value

    if sum(c["role"] == "controller" for c in data["components"]) != 1:
        add("CONTROLLER_COUNT", "/components", "当前契约需要且仅支持一个主控声明。", "提供一个 controller，其他控制或驱动器件标为 peripheral/driver。")
    if not data["functions"]:
        add("NO_FUNCTION", "/functions", "没有可验收的功能。", "至少描述一个功能、异常行为及验收条件。", "blocker")
    rail_values, loads = {}, defaultdict(list)
    for index, rail in enumerate(data["rails"]):
        path = f"/rails/{index}"
        rail_values[rail["id"]] = (
            fact_value(rail["voltage_fact"], path + "/voltage_fact", "voltage"),
            fact_value(rail["capacity_ma_fact"], path + "/capacity_ma_fact", "number"))
    for index, component in enumerate(data["components"]):
        path = f"/components/{index}"
        fact_value(component["model_fact"], path + "/model_fact", "text")
        ref("rails", component["rail"], path + "/rail")
        supply = fact_value(component["supply_voltage_fact"], path + "/supply_voltage_fact", "voltage")
        rail_voltage = rail_values.get(component["rail"], (None, None))[0]
        if supply and rail_voltage and (rail_voltage["min_v"] < supply["min_v"] or rail_voltage["max_v"] > supply["max_v"]):
            add("SUPPLY_VOLTAGE", path, "电源轨区间超出器件声明的供电范围。", "核实供电范围或增加电源转换，不依赖是否显式列出电源引脚。")
        current = fact_value(component["current_ma_fact"], path + "/current_ma_fact", "number")
        loads[component["rail"]].append(current)
    rail_positions = {rail["id"]: index for index, rail in enumerate(data["rails"])}
    for rail, values in loads.items():
        capacity = rail_values.get(rail, (None, None))[1]
        if capacity is not None and all(value is not None for value in values) and sum(values) > capacity:
            add("POWER_BUDGET", f"/rails/{rail_positions[rail]}/capacity_ma_fact", f"{rail} 声明负载 {sum(values):g} mA 超过容量 {capacity:g} mA。", "调整电源容量、负载或峰值预算。")

    pin_voltages, endpoints, membership = {}, defaultdict(list), defaultdict(list)
    for index, pin in enumerate(data["pins"]):
        path = f"/pins/{index}"
        ref("components", pin["component"], path + "/component")
        endpoints[(pin["component"], pin["name"])].append(pin["id"])
        pin_voltages[pin["id"]] = fact_value(pin["voltage_fact"], path + "/voltage_fact", "voltage")
    for endpoint, names in endpoints.items():
        if len(names) > 1:
            add("PHYSICAL_PIN_ALIAS", "/pins", f"同一物理引脚 {endpoint} 被声明为多个 ID：{names}。", "同一物理引脚只保留一个 ID。")
    for index, net in enumerate(data["nets"]):
        path = f"/nets/{index}"
        unique_refs(net["pins"], "pins", path + "/pins")
        if len(set(net["pins"])) < 2:
            add("NET_ENDPOINTS", path + "/pins", "网络需要至少两个不同端点。", "补全网络端点或移除无效网络。")
        pins = [indexes["pins"][key] for key in net["pins"] if key in indexes["pins"]]
        for pin in pins:
            membership[pin["id"]].append(net["id"])
            allowed = ("gpio", "signal") if net["kind"] == "signal" else (net["kind"],)
            if pin["kind"] not in allowed:
                add("NET_KIND", path, f"引脚 {pin['id']} 类型与网络类型不符。", "区分信号、电源和地网络。")
        drivers = [p for p in pins if p["direction"] == "output"]
        if len(drivers) > 1:
            add("MULTIPLE_DRIVERS", path, "多个声明为 output 的引脚直接相连。", "检查驱动冲突；开漏/三态等特殊拓扑尚不支持，不能忽略此错误。")
        reviewed_bus = "expansion" in data and net["id"] in ("SDA", "SCL")
        if net["kind"] == "signal" and not drivers and not reviewed_bus:
            add("NO_DRIVER", path, "信号网未声明驱动源。", "补充驱动或经验证的偏置电路；不猜测上拉和按钮电路。", "blocker")
        for driver in drivers:
            output = pin_voltages.get(driver["id"])
            for receiver in pins:
                accepted = pin_voltages.get(receiver["id"])
                if receiver["direction"] == "input" and output and accepted:
                    if output["min_v"] < accepted["min_v"] or output["max_v"] > accepted["max_v"]:
                        add("VOLTAGE_RANGE", path, f"{driver['id']} 输出区间未包含于 {receiver['id']} 接受区间。", "核实电平和阈值，增加电平转换或调整连接。")
        if net["kind"] == "power":
            for pin in pins:
                component = indexes["components"].get(pin["component"])
                rail = rail_values.get(component["rail"], (None, None))[0] if component else None
                accepted = pin_voltages.get(pin["id"])
                if rail and accepted and (rail["min_v"] < accepted["min_v"] or rail["max_v"] > accepted["max_v"]):
                    add("SUPPLY_VOLTAGE", path, f"电源区间不满足 {pin['id']} 的声明要求。", "核实供电范围和电源轨。")
            rail_ids = {indexes["components"][p["component"]]["rail"] for p in pins if p["component"] in indexes["components"]}
            if len(rail_ids) > 1:
                add("RAIL_SHORT", path, "不同电源轨被同一电源网连接。", "检查电源连接，转换器两端应使用不同网络。")
    pin_positions = {pin["id"]: index for index, pin in enumerate(data["pins"])}
    for pin_id, nets in membership.items():
        if len(set(nets)) > 1:
            add("PIN_REUSE", f"/pins/{pin_positions[pin_id]}", pin_id + " 被分配到多个网络：" + ", ".join(nets), "重新分配引脚，或将本来相连的端点归入同一个网络。")

    for index, resource in enumerate(data["resources"]):
        path = f"/resources/{index}"
        capacity = fact_value(resource["capacity_fact"], path + "/capacity_fact", "number")
        demands = []
        for claim_index, claim in enumerate(resource["claims"]):
            at = path + f"/claims/{claim_index}"
            ref("components", claim["component"], at + "/component")
            demands.append(fact_value(claim["units_fact"], at + "/units_fact", "number"))
        if capacity is not None and all(value is not None for value in demands) and sum(demands) > capacity:
            add("RESOURCE_BUDGET", path, f"资源需求 {sum(demands):g} 超过容量 {capacity:g}。", "调整资源分配或功能组合。")

    for index, function in enumerate(data["functions"]):
        path = f"/functions/{index}"
        unique_refs(function["components"], "components", path + "/components")
        unique_refs(function["nets"], "nets", path + "/nets")
        if not function["components"]:
            add("FUNCTION_COMPONENTS", path, "功能未关联任何器件。", "声明实现此功能的器件。", "blocker")
        for key in ("behavior_fact", "failure_fact", "acceptance_fact"):
            fact_value(function[key], path + "/" + key, "text")
        for net_id in function["nets"]:
            net = indexes["nets"].get(net_id)
            if net:
                actual = {indexes["pins"][p]["component"] for p in net["pins"] if p in indexes["pins"]}
                if not actual.issubset(function["components"]):
                    add("FUNCTION_SCOPE", path, "功能网络包含未列在功能依赖中的器件。", "补全功能器件依赖，便于后续变更追踪。")
    for key, fact_id in data["constraints"].items():
        if fact_id is not None:
            fact_value(fact_id, "/constraints/" + key, "text")

    firmware = data["firmware"]
    modern = data["spec_version"] == "0.2"
    if modern:
        workflow = data["workflow"]
        unique_refs(workflow["locked_components"], "components", "/workflow/locked_components")
        if workflow["entry"] == "product_goal" and workflow["locked_components"]:
            add("ENTRY_CONFLICT", "/workflow/entry", "已有锁定硬件应使用 existing_hardware 或 mixed 入口。", "保留锁定器件并修正入口。")
        if workflow["entry"] != "product_goal" and not workflow["locked_components"]:
            add("LOCKED_HARDWARE_REQUIRED", "/workflow/locked_components", "已有硬件或混合入口未记录锁定器件。", "核实已有硬件并记录约束；只有目标时使用 product_goal。", "blocker")
        generate = workflow["generate_firmware"]
        if generate is None:
            add("FIRMWARE_DECISION_REQUIRED", "/workflow/generate_firmware", "尚未确定是否交付固件。", "按本次交付目标决定，不从是否存在源码推断。", "blocker")
        if ((data["project"]["mode"] == "hardware_only" and generate is True)
                or (data["project"]["mode"] == "codesign" and generate is False)):
            add("MODE_CONFLICT", "/workflow/generate_firmware", "模式与固件交付选择冲突。", "仅硬件不交付固件；协同模式交付固件；适配模式可独立选择。")
        reference = workflow["reference_source"]
        policy = workflow["reference_modification"]
        if reference is not None:
            source = ref("sources", reference, "/workflow/reference_source")
            if source and source["kind"] != "reference":
                add("REFERENCE_KIND", "/workflow/reference_source", "源码或接口参考必须记录为 reference 来源。", "记录准确版本、路径或链接及用途。")
            if policy is None:
                add("REFERENCE_POLICY_REQUIRED", "/workflow/reference_modification", "有参考资料时需明确修改权限状态。", "填写 allowed、forbidden 或 unspecified；未约定不代表可修改。", "blocker")
        elif policy is not None:
            add("REFERENCE_POLICY_CONFLICT", "/workflow/reference_modification", "没有参考源码或接口资料却声明了其修改权限。", "无参考时使用 null，不能据此授权修改未来输入。")
        if data["project"]["mode"] == "adapt_firmware" and reference is None:
            add("FIRMWARE_REFERENCE", "/workflow/reference_source", "适配模式需要参考源码或可靠接口文档。", "提供参考来源，或按无源码协同设计处理。", "blocker")
        if generate is True and firmware is None:
            add("FIRMWARE_REQUIRED", "/firmware", "固件交付需要框架配置。", "记录核实后的框架；源码参考不是前提。", "blocker")
        if generate is False and firmware is not None:
            add("FIRMWARE_OUTPUT_CONFLICT", "/firmware", "不交付固件时不应声明固件产物配置。", "设 firmware=null，将接口约束保留在 interface_bindings。")
    if not modern and data["project"]["mode"] != "hardware_only" and firmware is None:
        add("FIRMWARE_REQUIRED", "/firmware", "所选模式需要固件配置。", "声明框架与硬件接口绑定。", "blocker")
    if not modern and data["project"]["mode"] == "hardware_only" and firmware is not None:
        add("MODE_CONFLICT", "/firmware", "hardware_only 模式不生成固件契约。", "将 firmware 设为 null，或选择需要固件的模式。")
    if firmware is not None:
        fact_value(firmware["framework_fact"], "/firmware/framework_fact", "text")
    if not modern and firmware is not None:
        if firmware["reference_source"] is not None:
            ref("sources", firmware["reference_source"], "/firmware/reference_source")
        if data["project"]["mode"] == "adapt_firmware" and firmware["reference_source"] is None:
            add("FIRMWARE_REFERENCE", "/firmware/reference_source", "适配模式需要参考固件或可靠接口文档。", "提供来源；协同设计模式无需已有源码。", "blocker")
    if modern or firmware is not None:
        binding_path = "/interface_bindings" if modern else "/firmware/bindings"
        symbols, bound_nets = set(), set()
        for index, binding in enumerate(interface_bindings(data)):
            path = f"{binding_path}/{index}"
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", binding["symbol"]):
                add("BINDING_SYMBOL", path + "/symbol", "固件符号不是有效标识符。", "使用字母、数字和下划线且不以数字开头。")
            if binding["symbol"] in symbols:
                add("DUPLICATE_SYMBOL", path, "固件符号重复。", "使用唯一符号。")
            symbols.add(binding["symbol"])
            net = ref("nets", binding["net"], path + "/net")
            pin = ref("pins", binding["controller_pin"], path + "/controller_pin")
            component = indexes["components"].get(pin["component"]) if pin else None
            if not pin or not component:
                continue
            if component["role"] != "controller" or pin["kind"] != "gpio":
                add("BINDING_PIN", path, "绑定端点不是主控 GPIO。", "引用主控的 GPIO 声明。")
            if net and (net["kind"] != "signal" or pin["id"] not in net["pins"]):
                add("BINDING_NET", path, "固件引脚没有连接到指定信号网。", "让电路连接和固件绑定引用同一网络端点。")
            bound_nets.add(binding["net"])
        required_nets = {net_id for function in data["functions"] for net_id in function["nets"]
                         if any(indexes["components"].get(indexes["pins"].get(pin_id, {}).get("component"), {}).get("role") == "controller"
                                and indexes["pins"].get(pin_id, {}).get("kind") == "gpio"
                                for pin_id in indexes["nets"].get(net_id, {}).get("pins", []))}
        for net_id in sorted(required_nets - bound_nets):
            add("MISSING_BINDING", binding_path, "功能信号网缺少共享接口绑定：" + net_id, "补充与电路一致的接口符号。", "blocker")
    if not findings and "expansion" in data:
        from .devkit import expansion
        try:
            expansion(data)
        except ValueError as error:
            add("EXPANSION_CONTRACT", "/expansion", str(error), "核对开发板版本、线束与实际 I²C 电路。")
    if not findings and data.get("endpoint_locks"):
        from .interfaces import matches_lock, resolved_bindings
        bindings = resolved_bindings(data)
        seen = set()
        for index, lock in enumerate(data["endpoint_locks"]):
            at = f"/endpoint_locks/{index}"
            key = (lock["component"], lock["pin"], lock["symbol"])
            if key in seen:
                add("DUPLICATE_ENDPOINT_LOCK", at, "物理端点与信号重复锁定。", "只保留一份有来源的约束。")
            seen.add(key)
            source = ref("sources", lock["source"], at + "/source")
            if source and source["kind"] == "test_fixture" and data["project"]["purpose"] == "design":
                add("FIXTURE_IN_DESIGN", at, "真实端点不能引用合成来源。", "核实锁定依据。")
            if not matches_lock(lock, bindings):
                add("LOCKED_ENDPOINT_MISMATCH", at, "物理端点与约定网络、信号或主控方向不一致：" +
                    lock["component"] + "." + lock["pin"], "保持约定外部连接并检查内部映射。")
    return result()


def interface_bindings(data):
    """Read shared bindings from a structurally valid versioned specification."""
    if data["spec_version"] == "0.2":
        return data["interface_bindings"]
    return data["firmware"]["bindings"] if data["firmware"] else []


def design_contract(data):
    """Derive a shared interface contract only after successful spec checks."""
    report = validate(data)
    if report["status"] != "spec_checks_passed":
        raise ValueError("Blocked or invalid specifications cannot emit a design contract")
    contract = {"contract_version": data["spec_version"], "project": data["project"],
            "basis": "declared_spec_only", "facts": data["facts"], "sources": data["sources"],
            "components": data["components"], "rails": data["rails"], "pins": data["pins"],
            "nets": data["nets"], "resources": data["resources"], "functions": data["functions"],
            "constraints": data["constraints"], "firmware": data["firmware"],
            "checks_not_run": {key: value for key, value in report["checks"].items() if value == "not_run"}}
    if data["spec_version"] == "0.2":
        contract.update(workflow=data["workflow"], interface_bindings=data["interface_bindings"])
    if "endpoint_locks" in data:
        contract["endpoint_locks"] = data["endpoint_locks"]
    if "expansion" in data:
        contract["expansion"] = data["expansion"]
    return contract
