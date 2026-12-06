"""Compare v0.2 design revisions and enforce the baseline's part identity locks.

Comparison describes work to redo; it never grants permissions or performs EDA/builds.
"""
import copy
import hashlib
import json

from .spec import validate

COLLECTIONS = ("sources", "facts", "components", "rails", "pins", "nets", "resources", "functions")


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _record(value):
    value = copy.deepcopy(value)
    for key in ("sources", "pins", "components", "nets"):
        if isinstance(value.get(key), list):
            value[key] = sorted(value[key])
    if isinstance(value.get("claims"), list):
        value["claims"] = sorted(value["claims"], key=lambda item: json.dumps(item, sort_keys=True))
    return value


def _index(data, field):
    return {item["id"]: _record(item) for item in data[field]}


def _identity(data, component):
    facts = {fact["id"]: fact for fact in data["facts"]}
    return {"role": component["role"], "model": facts[component["model_fact"]]["value"]}


def _bindings(data):
    pins = {pin["id"]: pin for pin in data["pins"]}
    return {item["symbol"]: {"net": item["net"], "controller_pin": item["controller_pin"],
                            "component": pins[item["controller_pin"]]["component"],
                            "physical_pin": pins[item["controller_pin"]]["name"]}
            for item in data["interface_bindings"]}


def compare_specs(baseline, candidate):
    """Return a new report without modifying either input.

    A locked component preserves its ID, role and resolved exact model. Connections
    may change with the task; ordinary voltage/resource/recipe gates still apply.
    The candidate cannot remove baseline locks. No implicit v0.1 migration/unlock.
    """
    report = {"change_report_version": "0.1", "status": "blocked", "findings": [],
              "changes": [], "binding_changes": [], "locked_components": [],
              "affected_functions": [], "required_actions": [],
              "checks": {"baseline_spec": "not_run", "candidate_spec": "not_run", "baseline_locks": "not_run"},
              "limits": ["Only the supplied baseline is protected; omitting/replacing it is not history enforcement.",
                         "Part locks cover component ID, role and resolved model; they do not freeze every net or prove external facts.",
                         "Required actions describe invalidated evidence, not completed implementation or granted source permissions.",
                         "EDA regeneration creates a new project; arbitrary in-place schematic/PCB/firmware editing is not implemented."]}

    def finding(code, path, message):
        report["findings"].append({"code": code, "path": path, "message": message,
                                   "action": "Preserve the baseline lock or resolve the design decision explicitly; no force override is provided."})

    for name, data in (("baseline", baseline), ("candidate", candidate)):
        checked = validate(data)
        report["checks"][name + "_spec"] = checked["status"]
        if checked["status"] != "spec_checks_passed":
            finding("INVALID_" + name.upper(), "/" + name, "Spec must pass before revision comparison")
            report[name + "_findings"] = checked["findings"]
        elif data["spec_version"] != "0.2":
            finding("REVISION_V02_REQUIRED", "/" + name + "/spec_version", "Migrate explicitly before comparing locks; v0.1 is not silently converted")
    if report["findings"]:
        return report
    report.update(baseline_document_sha256=_digest(baseline), candidate_document_sha256=_digest(candidate))
    old_parts, new_parts = _index(baseline, "components"), _index(candidate, "components")
    new_locks = set(candidate["workflow"]["locked_components"])
    for key in sorted(baseline["workflow"]["locked_components"]):
        before = _identity(baseline, old_parts[key])
        after = _identity(candidate, new_parts[key]) if key in new_parts else None
        report["locked_components"].append({"id": key, "before": before, "after": after,
                                            "retained": key in new_locks and before == after})
        if key not in new_parts:
            finding("LOCKED_COMPONENT_REMOVED", "/components/" + key, "Locked component was removed or renamed: " + key)
        elif before != after:
            finding("LOCKED_IDENTITY_CHANGED", "/components/" + key, "Locked role/exact model changed, including through an indirect model fact: " + key)
        if key not in new_locks:
            finding("BASELINE_LOCK_REMOVED", "/workflow/locked_components", "Candidate cannot drop the baseline lock: " + key)
    report["checks"]["baseline_locks"] = "blocked" if report["findings"] else "passed"

    changed = {}
    for field in COLLECTIONS:
        old, new = _index(baseline, field), _index(candidate, field)
        changed[field] = set()
        for key in sorted(old.keys() | new.keys()):
            if old.get(key) != new.get(key):
                changed[field].add(key)
                report["changes"].append({"collection": field, "id": key, "before": old.get(key), "after": new.get(key)})
    for field in ("project", "workflow", "firmware", "constraints"):
        old, new = copy.deepcopy(baseline[field]), copy.deepcopy(candidate[field])
        if field == "workflow":
            old["locked_components"], new["locked_components"] = sorted(old["locked_components"]), sorted(new["locked_components"])
        if old != new:
            report["changes"].append({"collection": field, "id": None, "before": old, "after": new})
    old_bindings, new_bindings = _bindings(baseline), _bindings(candidate)
    for key in sorted(old_bindings.keys() | new_bindings.keys()):
        if old_bindings.get(key) != new_bindings.get(key):
            item = {"symbol": key, "before": old_bindings.get(key), "after": new_bindings.get(key)}
            report["binding_changes"].append(item)
    # Binding order and record order are not behavioral changes.
    if report["binding_changes"]:
        report["changes"].append({"collection": "interface_bindings", "id": None,
                                   "before": old_bindings, "after": new_bindings})
    changed_nets = set(changed["nets"])
    for data in (baseline, candidate):
        changed_nets.update(net["id"] for net in data["nets"] if set(net["pins"]) & changed["pins"])
    for item in report["binding_changes"]:
        for side in ("before", "after"):
            if item[side]:
                changed_nets.add(item[side]["net"])
    global_change = bool(changed["rails"] or changed["resources"] or changed["sources"])
    affected = set()
    for data in (baseline, candidate):
        for function in data["functions"]:
            fact_ids = {function[k] for k in ("behavior_fact", "failure_fact", "acceptance_fact")}
            if (global_change or function["id"] in changed["functions"] or
                    set(function["nets"]) & changed_nets or set(function["components"]) & changed["components"] or
                    fact_ids & changed["facts"]):
                affected.add(function["id"])
    # Other facts can change supply/model/limits; conservative invalidation avoids inheriting old passes.
    if changed["facts"]:
        affected.update(f["id"] for data in (baseline, candidate) for f in data["functions"])
    report["affected_functions"] = sorted(affected)
    workflow_changed = any(item["collection"] == "workflow" for item in report["changes"])
    electrical = any(changed[k] for k in ("facts", "components", "rails", "pins", "nets", "resources")) or bool(report["binding_changes"])
    behavior = bool(changed["functions"] or changed["facts"] or report["binding_changes"])
    actions = report["required_actions"]
    if report["changes"]:
        actions.extend(["review_requirement_sources_and_scope", "validate_candidate_and_export_interfaces"])
    if electrical:
        actions.extend(["plan_and_regenerate_hardware", "live_library_and_netlist_check", "schematic_drc_format_and_reopen"])
    if candidate["workflow"]["generate_firmware"] and (electrical or behavior or baseline["firmware"] != candidate["firmware"] or workflow_changed):
        actions.extend(["sync_firmware_interfaces", "test_affected_firmware_behavior", "build_target_firmware", "cross_check_actual_eda_sdk_and_image"])
    if workflow_changed:
        actions.append("review_independent_firmware_reference_and_permission_choices")
    report["status"] = "blocked" if report["findings"] else "change_ready" if report["changes"] else "unchanged"
    report["checks_not_run"] = {k: "not_run" for k in ("eda", "schematic_drc", "format", "firmware_build", "pcb", "hardware_test")}
    return report


def change_markdown(report):
    lines = ["# 设计变更比较", "", "状态：`" + report["status"] + "`", "",
             "仅比较声明与基线锁定；以下工作尚未执行。", ""]
    for item in report["findings"]:
        lines.append("- " + item["code"] + ": " + item["message"])
    for item in report["binding_changes"]:
        lines.append("- " + item["symbol"] + ": " + str(item["before"]) + " → " + str(item["after"]))
    lines.extend(["", "需重新执行："] + ["- " + item for item in report["required_actions"]])
    lines.extend(["", "范围与限制："] + ["- " + item for item in report["limits"]])
    return "\n".join(lines) + "\n"
