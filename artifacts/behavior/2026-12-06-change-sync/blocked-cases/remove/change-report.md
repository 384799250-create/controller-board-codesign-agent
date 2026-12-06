# 设计变更比较

状态：`blocked`

仅比较声明与基线锁定；以下工作尚未执行。

- LOCKED_COMPONENT_REMOVED: Locked component was removed or renamed: pulldown_1
- BASELINE_LOCK_REMOVED: Candidate cannot drop the baseline lock: pulldown_1
- OUTPUT_1: {'net': 'out_1', 'controller_pin': 'gpio_4', 'component': 'controller', 'physical_pin': 'GPIO4'} → {'net': 'out_1', 'controller_pin': 'gpio_6', 'component': 'controller', 'physical_pin': 'GPIO6'}
- OUTPUT_3: {'net': 'out_3', 'controller_pin': 'gpio_6', 'component': 'controller', 'physical_pin': 'GPIO6'} → {'net': 'out_3', 'controller_pin': 'gpio_4', 'component': 'controller', 'physical_pin': 'GPIO4'}

需重新执行：
- review_requirement_sources_and_scope
- validate_candidate_and_export_interfaces
- plan_and_regenerate_hardware
- live_library_and_netlist_check
- schematic_drc_format_and_reopen
- review_independent_firmware_reference_and_permission_choices

范围与限制：
- Only the supplied baseline is protected; omitting/replacing it is not history enforcement.
- Part locks cover component ID, role and resolved model; they do not freeze every net or prove external facts.
- Required actions describe invalidated evidence, not completed implementation or granted source permissions.
- EDA regeneration creates a new project; arbitrary in-place schematic/PCB/firmware editing is not implemented.
