# 受限原理图生成 v0.1

这是共享规格到真实嘉立创 EDA 原理图的确定性适配器。输入仍是结构化 JSON，不解析自然语言，不调用模型。`plan` 只规划；`generate` 才启动隐藏的 CLI 会话并创建独立工程。

## 当前支持

历史配方 `esp32s3-external-io-v0.1` 使用以下真实系统库器件；当前升级为系列规则 `esp32s3-external-io-family-v0.2`，U1 在使用时查库匹配，其余基础器件保留固定身份：

| 位号 | 用途 | 料号 |
| --- | --- | --- |
| U1 | ESP32-S3-WROOM-1-N8R8，8MB Flash / 8MB Octal PSRAM | C2913201 |
| J1/J2/J3 | 四针排针，供电/复位/启动、GPIO、UART | C492403 |
| R1/R2 | EN 与 GPIO0 的 10kΩ 上拉 | C25804 |
| C1 | 10uF 供电去耦 | C15850 |
| C2 | 100nF 供电去耦 | C14663 |
| C3 | EN 对地 1uF | C15849 |

要求外接稳定电源，声明电压区间须落在 3.0–3.6V 内，电源能力至少 500mA；示例为 3.2–3.4V、600mA，给模组预留 500mA。该预算不包含外部负载。EN RC 和电容参考乐鑫资料，实际电源上升/下降时序仍须测量。

本节的模组 GPIO 输入只支持 `hardware_only`，一个主控和一个 GPIO 排针声明，以及 1–4 路数字输出直连。GPIO 白名单为 4/5/6/7；`GPIO4` 与 `IO4` 视为同一物理脚。模组物理脚号从实测库映射读取，不能把任意 GPIO 编号当作物理脚号。

GPIO35/36/37 被该型号 Octal PSRAM 占用；启动绑带、USB、UART 脚不作为通用输出分配。没有支持的型号、约束或引脚会明确阻断，不模糊替换，不忽略额外引脚。未使用的模组 IO/J2 触点带显式 NC 标记和原因，供电/EN/启动/UART 必须连接。

## 可选输出下拉（2026-12-06）

v0.2规格可以显式声明每路一个C25804 / 0603WAF1002T5E的10k输出下拉：主控/排针之外有1～4个peripheral，每个电阻pin1为信号、pin2为地且均为passive；每个信号恰好连接主控GPIO、排针和一个下拉，公共地显式关联主控物理脚40。每个电阻的电流预算至少为该电源上限除以10（单位mA，10kΩ），例如3.4V对应0.34mA。

只有该精确模型/拓扑可使用扩展，其他额外器件、地脚、网络或预算不足仍阻断。内部基础电路投影经检查后再补回每个电阻和地连接，最终plan.contract保留完整原规格与锁定关系；没有把完整需求删除后交付基础板。示例见 examples/behavior/logic-output-4-codesign/hardware.json。当前实际验证N16R8四路下拉，13器件/10网络，不继承到其他型号/组合。

生成图页的电源注释现在来自实际电压/能力声明，不固定写500mA。下拉用于偏置复位期间的高阻端点，完整上下电状态仍须实测。

## 使用

Python 3.10+；Python 运行代码仅使用标准库。真实生成还需要本机嘉立创 EDA 专业版 `4.1.126.e878aa07`、可访问的系统库和本地文件工程模式 `HALF_OFFLINE`。不会替用户切换运行模式。其他客户端版本必须重新验证后再扩展支持。

```powershell
# 先查看规划，不启动 EDA
python -m codesign_agent plan examples/hardware/s3_gpio_breakout.json --output work/s3-plan

# --cli 使用本机已检测到的安装位置
python -m codesign_agent generate examples/hardware/s3_gpio_breakout.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/s3-generated

# 变更输入，在新工程中重新生成
python -m codesign_agent generate examples/hardware/s3_gpio_changed.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/s3-changed

# 声明层检查、契约和接口 CSV
python -m codesign_agent validate examples/hardware/s3_gpio_breakout.json --output work/s3-spec
```

输出目录必须尚不存在。`generate` 成功退出 0，失败退出 2；不支持的输入在启动 EDA 前阻断。CLI 超时可能仍在执行，不能直接重放有副作用的命令。

工程首先写入 EDA 返回的允许工程根目录；检查后完整复制至输出的 `project/`。工程默认模板可能附带空白原理图/PCB/拼板页，这些不代表生成了 PCB。报告中的 `schematic_name` 指向实际生成的图页；打开工程后查看该原理图。

| 输出 | 内容 |
| --- | --- |
| input.json / plan.json | 输入快照、器件/网络规划、共享契约和来源 |
| project/ | 可编辑 `.eprj3` 文件夹工程及依赖 |
| exports/bom.csv | EDA 实际 BOM；该版本内容为制表符分隔 |
| exports/netlist.enet | EDA 实际 JLCEDA JSON 网表 |
| exports/schematic.png | 实际原理图导出图片 |
| generation-report.json | 分项状态、输入 SHA256、限制、未用引脚原因及清理结果 |
| evidence/ | 命令、真实响应、已安装版本 API 文档、执行脚本 |

## 验证门禁

1. 共享规格先通过结构、引用、电压与预算检查，再检查配方支持范围。
2. 按固定库 UUID/器件 UUID 读取，核对型号、厂家型号、C 编号、符号、封装和全引脚表；放置后再次核对。
3. Source API 写入后分别等待落盘与画布一致，再读取实际网表。比较全部网络及每条网络的完整端点集合，阻断意外短接、缺线和附加网络。
4. 严格原理图 DRC 明细必须为空，布尔门禁必须为 true；warning 也会阻断。文件格式检查另行记录，不与 DRC 混同。
5. 关闭并重新打开工程，再核对全部连接、器件数量/料号/厂家型号、DRC。每次仅关闭适配器自己创建的会话。

`schematic_verified` 只表示以上原理图检查通过。`not_run` 表示未执行；失败时 `not_verified` 表示操作已尝试但未拿到完整通过证据。格式可能为 `passed_with_warnings`，必须查看具体明细。

当前文件格式检查为 0 error、1 warning、1 info：客户端 Source 新建图页缺 CANVAS，编辑器使用缺省画布配置；跨文档 schematic 引用无法用单文件确认。未关闭规则或改写文件来隐藏这些诊断。

## 边界

没有稳压器、USB 插口、ESD 或自动下载电路，也没有 PCB、制造文件、固件生成/编译或实板功能验证。GPIO 启动态、实际逻辑门限/电流、射频、布局与去耦效果都需要后续设计和测试。库中不少引脚电气方向为 Undefined，DRC 通过不能证明供电/功能正确。

自由文本行为/异常/验收说明保留在共享契约中，当前配方只实现声明的接口连接，不自动实现文本描述的运行行为。GPIO 变更演示为新工程重生成，不是保留手工修改的增量 ECO。

测试：`python -m unittest discover -s tests -v`；JS 身份和属性门禁另用 `node --test tests/test_eda_library.cjs`。Node 只用于开发测试，不是 Python 生成入口的依赖。

原始执行证据与失败记录见[阶段验证报告](verification/2026-12-06-schematic-generation.md)。机器猫不参与该配方的设计。

## 可选的上游选型门禁

新增 `select` 和 `plan/generate --selection REQUEST.json`，详见[模组选型](module-selection.md)。目录可比较 34 个 ESP32 型号，当前 PCB 天线 S3-WROOM-1 的 9 个已核实型号可尝试共用系列规则；N8R8/N16R8/N8R2 已实跑原理图生成与重开。[N8R2 两路案例](verification/2026-12-13-consistency.md)已修正早期 J2 文字并按实际接线重开核对。选型报告不能替代库身份、工程回读、DRC、格式、编译或实板检查。

当前运行时匹配后的 plan/resolution/cache 等输出和限制，以[系列匹配说明](runtime-matching.md)为准。表中 U1/C2913201 是历史 N8R8 案例；选择 N16R8 时由实际库查询获得 C2913202，没有固定替换表。

## 0.15：成品板外接的原生温度探头

独立适配器使用 v0.2 声明的扩展板，`plan/generate` 接受已核对的硬件及协同输入。只在扩展板放置 U1、J1、R1、R2、C1，图上标明外接开发板的准确版本、四线连接、供电、线长与地址。100 mm 主案例与 75 mm 仅硬件变体均已真实重开，后者没有固件构建。生成原理图后再用 `expansion-board` 创建 PCB，不把原理图通过当成整板完成。[复现条件与命令](../examples/behavior/devkit-temperature/README.md)。
