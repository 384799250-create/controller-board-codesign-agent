# 统一软硬件设计规格 v0.1

本模块接收显式 JSON 规格，用确定性程序检查结构与声明之间的一致性。Python 3.10+，只依赖标准库，不需要模型、网络、EDA 客户端或固件源码。

机器猫仅在后续验证阶段使用；本规格设计不依赖任何具体改造案例。示例全部为合成数据，不描述真实可用的 ESP32-S3 模组。

## 输入组织

完整格式以 [正常示例](../examples/specs/normal.json) 和 [结构检查实现](../codesign_agent/spec.py)为准。字段均须显式出现，不接受未定义字段；未知工程参数通过 `facts` 表达，不用猜测值或散落的 null 替代。

| 顶层字段 | 内容与当前约束 |
| --- | --- |
| spec_version | 当前只接受 `0.1` |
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
| firmware | `{framework_fact, reference_source, bindings}` 或 null；binding 为 `{symbol, net, controller_pin}` |

对象 ID 在所属集合内唯一，以字母开头，仅接受字母、数字、`_`、`-`；引用不存在、重复 ID、重复列表引用都会报错。物理引脚按 `(component, name)` 唯一，调用方必须使用一致的硬件引脚名；具体模组的别名归一化属于后续器件支持库的责任。

`pins.kind` 为 gpio / signal / power / ground；`direction` 为 input / output / passive；`nets.kind` 为 signal / power / ground。当前不支持开漏、三态或差分拓扑的专用语义，不应将未知拓扑声明成被动端点以绕过检查。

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

## 三种模式

| mode | 本阶段的要求 |
| --- | --- |
| hardware_only | firmware 必须为 null；可派生硬件接口表，无需源码或框架 |
| adapt_firmware | firmware 必填；reference_source 必须引用已记录的参考固件或可靠接口文档 |
| codesign | firmware 必填；reference_source 可为 null；已有源码不是必需输入 |

绑定的 `controller_pin` 必须是主控 GPIO，存在于指定信号网络内；符号不可重复。功能使用的主控 GPIO 信号网须提供绑定。绑定只是一份接口契约，本阶段不生成驱动、业务代码或宣称固件实现完成。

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
```

`--output` 必须是尚不存在的目录；防止旧的成功产物混入新失败结果。不传该参数时仅向终端输出 JSON。输入限 2 MB，拒绝重复 JSON 键和非有限 JSON 数值。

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
