# ESP32 模组选型与方案比较 v0.2

选型放在原理图规划之前：先记录需求和来源，再筛选候选，解释推荐、排除与待确认项。当前只覆盖 ESP32；STM32 按用户要求留到后续开发。此确定性工具接受结构化 JSON；使用 [Skill 入口](../skills/controller-board-codesign/SKILL.md)时由宿主 Agent 根据自然语言和资料建立输入，完整行为路径尚待验收。

## 已核实的目录

| 家族 | 模组 | 配置 | 数量 |
| --- | --- | --- | --- |
| 经典 ESP32 | WROOM-32E / 32UE | N4/N8/N16，以及对应 R2 | 12 |
| ESP32-C3 | WROOM-02 / 02U | N4/N8 | 4 |
| ESP32-S3 | WROOM-1 / 1U | N4/N8/N16，以及对应 R2/R8 | 18 |

共 34 个**准确订货型号**，不是 34 个芯片家族。资料来自乐鑫官方模组手册，目录固定来源 URL、版本、PDF 页码、获取日期与 SHA256；摘录附在验证证据中。裸片、开发板、H 高温/定制款、S3 R16V、S2/C6/H2/P4 等尚未纳入，不能按相似名字推断。

经典 ESP32 支持 Bluetooth Classic 与 BLE，C3/S3 不支持 Bluetooth Classic。C3 的 USB Serial/JTAG 不等同于 USB OTG Device/Host。S3 R8 占用 GPIO35–37；经典 ESP32 R2 占用 GPIO16；经典 ESP32 的 GPIO34/35/36/39 只能输入。绑带脚默认不作为普通 GPIO 使用。

S3 R8 默认按 -40 至 65°C、8MiB PSRAM 筛选；官方另有启用 ECC 后升至 85°C、可用容量减少 1/16 的配置，当前不自动启用。目录不把默认 65°C 型号当作默认 85°C 型号。

## 输入

选型需求与详细电路规格分开。选型决定候选型号，电路规格再定义具体连接和功能。参考 `examples/selection/s3_memory.json`。

每个需求都是带 `status/value/sources/question` 的事实。`confirmed` 必须有来源；`unknown` 必须为 null 并写明确认问题；`proposed` 也会阻断推荐。无约束使用明确的 null/空数组/允许集合，不能用 unknown 代表“随便”。实际设计不接受合成来源。

| 字段 | 含义 |
| --- | --- |
| families | 允许家族：esp32 / esp32-c3 / esp32-s3，可选多个 |
| allowed_models | 限定候选的准确订货型号列表；null 表示已核实全目录 |
| requested_model | 用户指定的准确型号；null 表示自动比较；不自动替换不匹配的指定型号 |
| min_flash_kib / min_sram_kib / min_psram_kib | 明确的容量下限；1MiB=1024KiB，不能仅凭“语音/屏幕”等标签猜值 |
| antenna | pcb / external / either |
| ambient_c / supply_v | `{min,max}`，整个声明区间必须在器件允许区间内 |
| max_size_mm | `[宽,长,高]` 本体尺寸上限；null 表示无约束，按目录轴顺序比较 |
| required_features | 集成功能要求，例如 wifi_2_4ghz / ble / bluetooth_classic / dual_core / usb_host 等；精确允许值见代码 |
| gpios | 已指定 GPIO 与 input/output 方向；只做这些引脚的限制检查，不自动分配全部外设 |
| objective | least_memory_surplus 或 lowest_quoted_price |
| purchase | null，或含 quantity/max_unit_cny/quotes 的采购约束 |

SRAM 是物理总容量，不是应用可分配内存：例如 C3 的 400KiB 中有 16KiB 用于缓存。软件预算要考虑系统、缓存、DMA、缓冲区和预留；最终仍需要真实构建与运行测量。CPU 主频和架构列作比较资料，不用 MHz 推断跨架构等效性能。外设功能列表只证明存在该控制器，不证明并发、时序或复用分配已通过。

尺寸只比较模组本体，不检查天线净空、底板布局或整机安装。外接天线型号还需要另行选择天线及连接方案。

## 推荐规则

先执行全部硬约束。任何被排除的候选都有具体原因及资料来源。报告给出主推荐及最多三个有明确差异的备选，分别说明优势、取舍、验证状态和选定后的验证计划；合适的备选不足三个时不凑数。

- `least_memory_surplus`：在满足需求的候选中，比较 Flash/SRAM/PSRAM 容量。只有另一个候选三项容量都不大于它且至少一项更小时，才将它从最小余量前沿移除。没有把容量当作价格，也没有按字母顺序打破并列。
- `lowest_quoted_price`：按限定候选的有效报价比较采购单价。必须有适用于采购数量、当天有效且带来源的报价和库存声明。技术可行候选只要有一项缺报价，就暂停推荐并要求补证据，或明确缩小候选范围。
- 指定型号：仍检查全部约束；不符合时报告 no_match，不悄悄换成 N8R8。
- 主推荐继续由用户目标决定，不因某型号已有配方就偏向它。备选考虑同家族的 Flash/PSRAM 余量、有效报价、已有配方、另一种允许的天线或其他允许家族。
- 只有一个目标最优候选时确定主推荐；多个并列时没有唯一主推荐，列出取舍。名字排序只用于稳定展示，不代表优劣。
- 所有主推荐/备选必须满足同样的硬约束。更大容量不自动代表更便宜或更高性能；开发便利只作为明确说明的取舍，不给虚构综合分数。

报价每条含 model/unit_cny/quantity/available_quantity/source/as_of/valid_until。日期格式 YYYY-MM-DD，起止日期均包含在内，CLI 按北京时间的当前日期判断。不得把合成报价当作市场价格，也不把芯片/模组单价当成完整主板成本。

状态：`recommended` 有唯一主推荐、`selected` 已明确选择、`needs_choice` 有并列取舍、`blocked` 缺证据、`no_match` 当前目录无匹配项、`invalid` 格式或引用错误。无匹配只针对当前目录及配置范围，不等于市场不存在可用器件。

## 命令和工程交接

```powershell
# 只选型，输出 JSON 和可读的 Markdown 比较报告
python -m codesign_agent select examples/selection/wifi_small.json --output work/wifi-selection

# 选型后检查能否使用已提供的电路规格；成功才复制 selected-spec.json
python -m codesign_agent select examples/selection/s3_memory.json --design-spec examples/hardware/s3_gpio_breakout.json --output work/s3-selection

# 原理图规划/生成之前重新执行选型门禁
python -m codesign_agent plan work/s3-selection/selected-spec.json --selection examples/selection/s3_memory.json --output work/s3-plan-selected
python -m codesign_agent generate work/s3-selection/selected-spec.json --selection examples/selection/s3_memory.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/s3-generated-selected
```

可用 `--choose-model` 选择任何满足需求的目录型号，包括摘要未展开的候选；已确认的指定型号与其他硬约束仍须遵守。选择会保留原主推荐与比较理由。

```powershell
python -m codesign_agent select examples/selection/s3_memory.json --choose-model ESP32-S3-WROOM-1-N16R8 --output work/chosen-n16r8
```

未做过实板测试不是禁止推荐或选择的理由。N16R8 可以被选择，使用匹配型号的详细规格后，进入 S3-WROOM-1 系列规则的运行时查库/生成路径。选择成功仍不代表本项目工程已通过检查。`plan/generate` 也支持 `--choose-model`，须同时提供 `--selection`。唯一主推荐时保留原来的自动交接入口，不增加人工审批步骤。

输出目录必须不存在。`select` 推荐或明确选择成功退出 0；缺证据、并列、无匹配或工程交接阻断退出 1；无效输入/文件等错误退出 2。`plan/generate --selection` 门禁失败退出 2，启动 EDA 前阻断。不加 `--selection` 的原有命令仍表示使用明确指定型号的旧入口，不会暗中进行自动选型。

**选型支持与生成支持分别记录。** 34 个型号都有资料比较支持；已核实的 9 个 PCB 天线 S3-WROOM-1 型号可尝试共用系列规则，运行时核对库身份和几何；N8R8、N16R8、[N8R2](verification/2026-12-12-reassessment.md) 已有实际原理图记录。运行时目录的历史标记与新增复评证据分开。推荐 C3/经典 ESP32/1U 后，报告 `generation_support=not_adapted`，不创建虚假工程，也不改回 N8R8。模块和 GPIO 的 EDA 适配应逐项验证。

工程交接保留现有规格，不自动改写已确认型号；核对选型中的指定 GPIO/方向、电源区间，再通过原有共享规格与配方门禁。选型报告随规划写入 plan.json，构成可追溯依据。

报价示例为合成测试。`tools/run-selection-examples.py --output NEWDIR` 按 expected.json 记录的固定日期回放 11 个案例，不能用它宣称今天的最低市场价。正常 `select` 使用当前日期，没有绕过过期检查的 CLI 参数。

实际结果见[选型验证报告](verification/2026-12-06-module-selection.md)。

## 验证状态与报告字段

输入仍用 selection_version=0.1，输出增加 report_version=0.2。primary_recommendation 为主推荐；recommendations 是展开的方案及优劣；objective_finalists 保留原目标下全部并列候选。v0.2 的 alternatives 改为展开的非主推荐型号，读取旧报告的程序应依据 report_version 区分。

每个方案的 verification 分别记录资料核对、生成配方支持、带范围和哈希的历史案例，以及 this_project 的未执行状态。历史报告由 catalog/verification-cases.json 指向真实记录；哈希不匹配时标记 hash_mismatch，不引用为通过。缺少历史案例不会阻断资料推荐。

历史原理图通过只适用于记录的电路和版本，不是整个型号在所有项目中都已通过。选型快照不回写后续结果；新工程的实际检查状态应查看独立 generation-report.json。固件编译与实板状态单独记录。

当前 next_steps 是选定后的工作计划，不代表适配/测试已经执行，也尚未自动补齐其他系列的配方。查看[多方案比较验证](verification/2026-12-06-recommendations.md)。

当前 generation_support=runtime_match 表示可尝试系列规则，但实际查库/符号/封装与工程检查尚需执行；limited_recipe 保留已有 N8R8 基础的标记，同样在运行时重新查验。见[运行时匹配说明](runtime-matching.md)。
