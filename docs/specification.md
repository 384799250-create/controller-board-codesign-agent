# 统一软硬件设计规格 v0.1 / v0.2

本模块接收显式 JSON 规格，用确定性程序检查结构与声明之间的一致性。Python 3.10+，只依赖标准库，不需要模型、网络、EDA 客户端或固件源码。

机器猫仅在后续验证阶段使用；本规格设计不依赖任何具体改造案例。早期 specs 示例为合成数据；behavior 下另有基于真实器件和工程的宿主基准。

## 输入组织

旧格式见 [v0.1 正常示例](../examples/specs/normal.json)，新任务见 [v0.2 工作流示例](../examples/workflow/README.md)，结构以 [检查实现](../codesign_agent/spec.py)为准。字段均须按所选版本显式出现，不接受未定义字段；未知工程参数通过 `facts` 表达，不用猜测值或散落的 null 替代。用户无需手写这些 JSON；宿主从需求和可靠资料组织输入。

| 顶层字段 | 内容与当前约束 |
| --- | --- |
| spec_version | 接受 `0.1`、`0.2`；版本独立校验，不静默迁移 |
| project | `id`、`title`、`mode`、`purpose`；purpose 为 `design` 或 `test_fixture` |
| sources | `{id, kind, description}`；kind 为 requirement / datasheet / measurement / reference / test_fixture |
| facts | `{id, status, value, sources, question}`；参数值与来源分开，所有引用均校验 |
| components | `{id, role, model_fact, rail, current_ma_fact, supply_voltage_fact}`；本版一个主控、每器件一条电源轨 |
| rails | `{id, voltage_fact, capacity_ma_fact}`；声明电压范围与电流预算 |
| pins | `{id, component, name, kind, direction, voltage_fact}`；实体端点不能用多个 ID 伪装 |
| nets | `{id, kind, pins}`；网络至少两个不同端点，禁止一个端点跨多个命名网络 |
| resources | `{id, capacity_fact, claims:[{component, units_fact}]}`；通用资源容量与需求，单位由资源 ID/资料约定 |
| functions | `{id, description, components, nets, behavior_fact, failure_fact, acceptance_fact}`；功能、异常与验收显式关联 |
| constraints | `{mechanical_fact, cost_fact}`；引用文本约束，未指定约束用 null |
| firmware | v0.1：`{framework_fact, reference_source, bindings}` 或 null；v0.2：`{framework_fact}` 或 null，只记录固件交付配置 |
| workflow | 仅 v0.2，记录入口、锁定器件和独立固件选择，见下文 |
| interface_bindings | 仅 v0.2，`[{symbol, net, controller_pin}]`；与是否交付固件无关的共享接口 |

对象 ID 在所属集合内唯一，以字母开头，仅接受字母、数字、`_`、`-`；引用不存在、重复 ID、重复列表引用都会报错。物理引脚按 `(component, name)` 唯一，调用方必须使用一致的硬件引脚名；具体模组的别名归一化属于后续器件支持库的责任。

`pins.kind` 为 gpio / signal / power / ground；`direction` 为 input / output / passive；`nets.kind` 为 signal / power / ground。仅下述 v0.2 扩展允许指定开漏端点使用 inout。其他拓扑不应把未知连接声明成被动端点以绕过检查。

## 事实、证据与未知项

```json
{
  "id": "external_model",
  "status": "unknown",
  "value": null,
  "sources": [],
  "question": "请提供准确器件型号和数据手册。"
}
```

- `confirmed`：声明已确认，value 必须有效且至少提供一个存在的来源。
- `proposed`：方案候选，引用到该事实时阻塞通过，不能偷偷转成 confirmed。
- `unknown`：value 必须为 null，question 必须说明如何补充；引用到该事实时阻塞通过。
- 尚未参与任何器件、约束或功能引用的资料事实可以保留，但不会据此增加校验能力。
- 确认状态和来源都是输入声明；程序不能保证外部资料真实，也不独立核实引用内容。模型提取结果仍需可靠资料或确认过程。
- `purpose=design` 时，事实不能引用 `test_fixture` 来源。合成样本只能测试软件行为，不能用于实际选型。

参数类型由其用途决定：型号、框架、行为和验收为非空文本；电流以 mA 表示；电压以 V 表示，格式为 `{"min_v": 0, "max_v": 3.6}`，且 min ≤ max；数字必须是 0 到 1e12 的有限值，不接受布尔值充当数字。成本和机械约束本版只保存文本，不进行预算或几何求解。

## v0.1 三种模式（保留原语义）

| mode | 本阶段的要求 |
| --- | --- |
| hardware_only | firmware 必须为 null；可派生硬件接口表，无需源码或框架 |
| adapt_firmware | firmware 必填；reference_source 必须引用已记录的参考固件或可靠接口文档 |
| codesign | firmware 必填；reference_source 可为 null；已有源码不是必需输入 |

绑定的 `controller_pin` 必须是主控 GPIO，存在于指定信号网络内；符号不可重复。功能使用的主控 GPIO 信号网须提供绑定。绑定只是一份接口契约，本阶段不生成驱动、业务代码或宣称固件实现完成。

## v0.2 入口与独立交付选择

v0.2 将源码参考、共享绑定、固件交付拆开；硬件/供电/行为等公共字段沿用原结构。`workflow` 所有字段必填：

```json
{
  "entry": "mixed",
  "locked_components": ["output"],
  "generate_firmware": false,
  "reference_source": "reference_fixture",
  "reference_modification": "forbidden"
}
```

| 字段 | 规则 |
| --- | --- |
| entry | existing_hardware / product_goal / mixed；记录原始任务入口，不因后续选好硬件就改变 |
| locked_components | 唯一的 components ID 列表；已有硬件/混合输入至少一个；只有目标入口为空。此列表记录用户已有/锁定硬件，不等于所有已选候选器件 |
| generate_firmware | 严格布尔值；null 表示尚未确定，阻塞详细规格通过；不能用数字或文本代替布尔值 |
| reference_source | null 或一个 kind=reference 的 sources ID；描述应含实际路径/链接、版本与用途，可以是源码或可靠接口文档 |
| reference_modification | 无参考时为 null；有参考时为 allowed / forbidden / unspecified；有参考但为 null 时阻塞。unspecified 明确表示未约定，按只读处理，不赋予修改权限 |

`reference_source` 是否为空表达是否参考已有源码/接口资料，无需再声明一个可能与来源矛盾的开关。多份参考可记录在 sources 中，由主参考的描述标明组合及版本；当前不自动分析源码或校验许可证。

| mode | v0.2 规则 |
| --- | --- |
| hardware_only | generate_firmware=false；firmware=null；可有参考，必须保留共享接口 |
| adapt_firmware | 必须有 reference_source；generate_firmware 可为 true 或 false，分别交付固件适配或只交付匹配硬件与兼容性结论 |
| codesign | generate_firmware=true；参考可有可无 |

generate_firmware=true 时必须有 `firmware={framework_fact}`；false 时必须为 null。需要固件不等于允许修改参考源码：forbidden/unspecified 仍可用于参考与兼容设计，修改源文件的任务须另行解决约定。校验器只保存声明，不自行授权、打开或修改源文件。

`interface_bindings` 对三种模式采用相同端点与唯一符号规则，所有功能相关主控 GPIO 信号网都需要绑定。因此只做硬件也可导出带符号的接口 CSV，而无需伪造固件框架。其他电气、时序和行为约束仍由 facts/functions/nets 等共享字段记录；校验器不解算时序。

入口、锁定列表和选项是详细设计时的记录。需求探索可以先保留方案/未知项，不应为通过详细规格而假定硬件、主控或权限。校验器检查锁定 ID 存在和列表一致性，不会读取历史任务判断锁定型号是否被修改；宿主在变更时须对照原始需求与前版规格。

### 旧输入的兼容与迁移

v0.1 示例、校验结果语义和导出列名保持不变；不将旧输入自动改为 v0.2。需要迁移时另存新文件并保留原始文件/哈希：

1. 从当前任务记录入口和已锁定器件；从交付约定确定 generate_firmware，不从“有源码”推断交付。
2. 原 firmware.bindings 移到 interface_bindings；原 firmware.reference_source 移到 workflow.reference_source。
3. v0.1 硬件模式原本无绑定：按实际接口补齐共享绑定；不能虚构符号与端点。
4. 按任务补齐修改约定；未约定写 unspecified，无参考写 null，不推断 allowed。
5. 需要固件则保留 framework_fact 为固件产物配置，不需要则 firmware=null；重新执行校验。

现有 hardware_only 生成器可接收范围内的 v0.2 并将 workflow/interface_bindings 保留在 plan.contract；仍拒绝直接生成 adapt_firmware/codesign 总任务。完整任务需要硬件子任务时，宿主记录父规格/哈希与映射，不删除额外需求冒充完整支持。

## 已实现的校验

1. 结构、版本、枚举、事实状态、来源与对象引用，以及必需的功能行为、异常策略和验收条件。
2. 物理引脚别名重复、多网络重复分配、网络端点类型和多驱动源冲突；没有声明驱动源的信号网阻塞通过。
3. 驱动端声明输出电压区间必须包含于输入端声明接受区间；器件供电接受区间必须覆盖电源轨声明区间。
4. 每条电源轨的声明负载总和不得超过容量；每个资源的需求总和不得超过容量。输入应填写保守峰值预算，程序不猜测峰值。
5. 功能引用的网络器件须包含在功能依赖中；固件与硬件必须指向相同的信号端点。

这是声明层的保守区间计算，不计算 VIH/VIL、实际高低电平、GPIO 驱动电流、浪涌、热、电源质量或省略的负载，也不会发现输入没有提供的实体器件。真实器件库、数据手册约束和电路检查仍是后续必须实现的模块。

## 运行与输出

在仓库根目录运行：

```powershell
python -m codesign_agent validate examples/specs/normal.json --output work/spec-normal
python -m codesign_agent validate examples/workflow/hardware_reference.json --output work/workflow-hardware-reference
```

`--output` 必须是尚不存在的目录；防止旧的成功产物混入新失败结果。不传该参数时仅向终端输出 JSON。输入限 2 MB，拒绝重复 JSON 键和非有限 JSON 数值。

共享契约的 contract_version 与输入 spec_version 一致；v0.2 另含 workflow 和 interface_bindings。接口 CSV 的符号列：v0.1 保持 firmware_symbols，v0.2 使用 interface_symbols。report_version 仍为 0.1（检查报告格式未变）。

| status / 退出码 | 解释 | 输出 |
| --- | --- | --- |
| spec_checks_passed / 0 | 声明范围内的一致性检查通过 | report.json、report.md、design-contract.json、interfaces.csv |
| blocked / 1 | 缺少必要信息或有待确认参数 | 仅 report.json、report.md，含问题与处理方法 |
| invalid / 2 | 结构错误、无效引用或约束冲突 | 仅报告；解析/读写错误可能仅输出 stderr |

report.json 包含输入 SHA256、问题代码、定位路径、处理建议与检查范围。design-contract.json 由同一份已校验规格派生，供后续 EDA 与固件适配器共同消费，不是 EDA 工程或固件。CSV 从相同网络与绑定生成，防止两端各自维护引脚；导出时转义可能被表格软件解释为公式的文本。

`spec_checks_passed` 不表示器件受支持、工程规则通过或实板成功。报告将器件支持、EDA、原理图 DRC、PCB DRC、格式、固件构建、实板测试分别标为 `not_run`，且输出中没有“可以生产”状态。

## 验证与下一步

```powershell
python -m unittest discover -s tests -v
python tools/run-spec-examples.py
```

六个案例为正常协同规格、仅硬件、引脚冲突、电压冲突、电源预算超限和关键参数缺失。冲突案例返回非零码是预期成功检出。批量入口逐个检查状态、错误码、退出码及错误时是否确实没有生成契约，不把“有输出”当作通过。

下一阶段接入器件支持库与生成器，增加具体 ESP32-S3 模组的引脚/资源规则、已验证电路模块，以及将契约转成真实 EDA 工程和固件的路径。当前接口格式不以任何后续应用案例为前提。

## 可选的跨版本比较

数据格式仍为v0.2。`changes new.json --baseline previous.json --output new-dir`比较真实前版；validate/plan/generate可提供同一--baseline，在其他副作用前阻断基线锁定冲突。锁定保护组件ID、角色、解析model_fact后的准确型号，允许任务约定的接线变化；不能删锁来解锁。未提供基线的旧调用保持原行为，v0.1不会自动迁移。比较报告保留两份输入SHA256、变化与待复验任务，不将它们记为已执行。细节见[版本比较](changes.md)。

## 显式端点锁（可选）

在 v0.2 规格中，宿主可以添加 `"endpoint_locks": [{"component":"output_header","pin":"1","net":"out_1","symbol":"OUTPUT_1","direction":"output","source":"benchmark_request"}]`。pin 是组件物理名称而非数组索引，direction 为主控信号方向，source 必须引用实际来源。契约和改版比较保留这些约束；未添加时仍保护已锁定连接器的外部接线。此处由宿主整理，不让用户编写 JSON。

## 0.15：受限的双向总线

[0x49 规格](../examples/behavior/devkit-temperature/design.json)由宿主整理。`expansion=devkitc-lm75b-v1` 仅对应一款开发板、一个 LM75B、单控制器、3V3、100 kHz 和一组 4.7 kΩ ±1% 上拉。两条主控信号及传感器 SDA 使用 inout；传感器 SCL 为输入。采购板排针名 J1.12 / J1.15 对应 GPIO8 / GPIO9，扩展板 J1.2 / J1.3 是另一对端点。A2、A1 固定接地，A0 实际网决定 0x48 或 0x49，不能填写 8 位线上地址。型号、版本、内存、保留脚、针序、其他上拉、预留地址、电压、容量与上升沿预算都要复核。

`kit_ma=0` 仅表示开发板是该扩展供电轨的源端。3 mA 是分配给扩展板的设计预算。100 mm 是本例线长上限，150 pF 是每条总线的假设；不能据此推断 LDO 余量或实物电容。无固件交付时仍核对共享网络和接线。
