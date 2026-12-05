# 嘉立创 EDA CLI 能力验证：4.1.126

日期：2026-12-05（Asia/Shanghai）。本阶段验证的是底层 EDA 操作路径，不是 Agent 产品能力。

后续更新：本报告保留首次试验的真实错误。5 项 PCB 格式错误随后通过限定版本的配置补全修复，重开及实际编辑保存后通过；详见 [修复报告](2026-12-05-cli-config-repair.md)。仓库当前工程快照已替换为修复版，原文件另存于 `artifacts/cli-probe/repair/PCB2.before.epcb2`。

**结论：最小电路的生成、连接回读、工程持久化、PCB 基本操作、DRC 与导出可通过真实 CLI 完成，足以支持下一步构建受限范围的 Agent 原型。严格文件格式校验仍有未解决错误，复杂电路和自动布局布线尚未验证。**

## 环境与执行边界

| 项目 | 实际值 |
| --- | --- |
| 发行版与 CLI | 中国大陆桌面专业版 `lceda-pro`，`4.1.126.e878aa07` |
| 安装目录 | `D:/Embedded/software/LCEDA-Pro`（原注册路径通过 `sofy` 目录联接指向此处） |
| 可执行文件 | `D:/Embedded/software/LCEDA-Pro/lceda-pro.exe` |
| 编辑器 API 版本 | `4.1.126` |
| doctor endpoint | `JLCEDAProd96dc040` |
| doctor connected / versionMatch | `true` / `true` |
| bridgeVersion | `4.1.126.e878aa07` |
| mode query | `HALF_OFFLINE` |
| API 写入根目录 | 运行时查询的 `C:/Users/Administrator/Documents/LCEDA-Pro/projects` |
| 工程 | `Codesign CLI Capability Probe 20261205`，`.eprj3` 文件夹式工程 |
| 电路 | 两颗 C21190 / 0603WAF1001T5E / 1 kΩ 电阻，两个网络 LINK 与 RETURN |

官方 Skill 本次固定查阅版本为 `0b00b83a75f171301ebe4a786ae7ed298a4ab0d8`。每类实际使用的 API 通过安装版本的 `doc api` 查询签名；不按在线示例猜测参数。

使用独立 `open --headless true` 会话。所有本次创建的会话均以 `session close --session … --destroy true` 关闭，用户原有窗口保留。没有修改运行模式或用户已有工程。

## 实测能力矩阵

| 能力 | 实际验证 | 状态与边界 |
| --- | --- | --- |
| CLI 与本地桥接 | `--help`、`doctor`、`mode query`、`session list` | 通过 |
| 文档发现 | `doc api` 查询类、方法、参数类型；`doc format` 搜索类型 | 通过；仍需对版本变化重新查询 |
| 工程与原理图创建 | `dmt_Project.createProject/openProject`、`dmt_Schematic.createSchematic` | 生成实际文件；树中存在额外默认对象，调用方必须按身份回读，不能假定只有一个 Board |
| 器件查询 | `lib_Device.getByLcscIds('C21190')` | 返回并核对供应商编号、符号与封装关联 |
| 几何读取 | `lib_Symbol.getGeometry`、`sch_SourcePin.getGeometry` | 读取包围盒和引脚连接点 |
| 放置与连线 | `sch_SourcePrimitiveComponent.add/get`、`sch_SourcePrimitiveWire.add` | 两颗器件、两组导线；网表逐引脚断言正确 |
| 非法输入拦截 | 创建斜线导线 `[[100,100],[110,110]]` | 拒绝，错误为 `WIRE_GEOMETRY_INVALID` |
| 原理图 DRC | 未接线和补线后分别执行 `sch_Drc.check` | 4 个悬空引脚 → 0 违规；修复后严格门禁 true |
| 持久化与回读 | Source 持久化屏障、文档一致性屏障、关闭重开 | 通过；从磁盘重载后再次检查连接与 DRC |
| BOM、网表、PNG | `sch_ManufactureData.getBomFile/getNetlistFile/getPngFile` | 真实文件非空；BOM 为 2 个同型号电阻，PNG 已目视检查 |
| PCB 导入与摆放 | 关联 Board 后 `pcb_Document.importChanges`，再查询与修改器件 | 两颗真实封装；回读供应商器件关联和网络 |
| 板框与铜线 | `pcb_PrimitivePolyline.create` + `pcb_MathPolygon.createPolygon`；`pcb_PrimitiveLine.create` | 1 个矩形板框、6 段指定路径铜线；不是自动布局或自动布线 |
| PCB DRC | `pcb_Drc.checkDetailed` | 未连接问题 → `state=passed`、`totalCount=0`、`failedItems=0` |
| Gerber | `pcb_ManufactureData.getGerberFile` | ZIP 非空且可打开，包含铜层、丝印、阻焊与板框等 11 个条目；未做完整 CAM/生产验证 |
| 增量变更 | R2 → R20，再从原理图导入 PCB | 器件图元 ID、Unique ID、坐标及 6 条走线 ID 保持；两类 DRC 通过 |
| 独立工程快照复验 | 运行仓库脚本，打开复制到新目录的工程 | 回读预期网络、位置、6 条铜线和板框，并真实执行 DRC |
| 严格源文件格式检查 | `format validate`，检查嵌套 `value.ok` | 原理图有告警；非空 PCB 有 5 项错误，**未通过** |

## 电路与数据断言

最终位号为 R1、R20，原理图网表实际结构为 `components` 对象及每器件的 `pinInfoMap`，不是预设的顶层 `nets` 数组。

| 引脚 | 预期与实测网络 |
| --- | --- |
| R1.1 | RETURN |
| R1.2 | LINK |
| R20.1 | LINK |
| R20.2 | RETURN |

PCB 器件位置为 R1 `(400,400)`、R20 `(800,400)`，均为 API 坐标单位。板框试验值为 800 × 500 mil，约 20.32 × 12.70 mm。本测试回路用于连通性与工具验证，不提供任何产品功能，也不是 ESP32-S3 主控设计。

![最终原理图](../../artifacts/cli-probe/project/exports/changed-schematic.png)

## 发现的失败条件

### 返回成功不代表目标工程已生成

首次向另一个默认 Board 下的 PCB 导入所选原理图时，`importChanges` 返回 true，但紧随其后 `getAll()` 得到 0 个器件。调用脚本主动抛错，未继续走线或标记成功。

通过 `dmt_Board.createBoard` 和 `dmt_Pcb.createPcb` 建立并回读同板关联后，导入结果为预期的两个器件。该现象对应本次操作上下文，不据此断言所有跨板导入都失败。

适配器必须验证实际器件数、身份、网络与文件产物，不能只相信布尔返回。

### 冷启动就绪接口可能尚不可用

将手动分步操作整理成连续运行脚本时，刚 `open` 后立即 `waitForReady` 曾返回 false。安装版本文档也说明：消息主题未注册时会快速返回未就绪，而不等待超时。

复验入口改为对实际工程路径做有上限的就绪轮询，再打开图页并等待文档就绪；Source 写入与业务操作不盲目重试。修正前失败保留在 `replay-*-failure` 证据目录中，成功结果在 `replay` 与 `snapshot-replay` 中。

### 严格文件格式校验未全部通过

- 原理图：嵌套 `value.ok=true`，0 error、1 warning、1 info。warning 为 `SCH_PAGE` 缺少 `CANVAS`，info 为单文件无法验证另一个工程文档引用。
- 非空 PCB：顶层命令 `ok=true`，但嵌套 `value.ok=false`，5 error、0 warning、1 info。
- 5 个错误：`PREFERENCE.preferenceConfig` 缺失，以及 4 个 `PRIMITIVE` 配置缺少 `display`；错误码均为 `SCHEMA_REQUIRED`。
- 对照未编辑的默认空 PCB，得到 0 error、1 warning、1 info，未复现同一组 5 error。因此不能将问题直接归因于所有默认文件或确定为校验器误报。

这些 PCB 内容由客户端 API 与保存流程产生，没有手工修改源记录。实际能重开、回读和通过 PCB DRC，但这不能代替严格格式校验。当前保留原始错误；后续应进一步核对客户端生成数据与格式 schema 的一致性，或向官方反馈。未用 `--lenient` 隐藏错误。

## 复现入口与产物

- [运行说明](../../tools/cli-probe/README.md)
- [PowerShell 复验入口](../../tools/cli-probe/verify-saved-project.ps1)
- [工程身份](../../artifacts/cli-probe/identity.json)
- [固定工程清单](../../artifacts/cli-probe/project/Codesign%20CLI%20Capability%20Probe%2020261205.eprj3)
- [最终 BOM](../../artifacts/cli-probe/project/exports/changed-bom.csv)
- [最终网表](../../artifacts/cli-probe/project/exports/changed-netlist.enet)
- [Gerber 导出样本](../../artifacts/cli-probe/project/exports/changed-gerber.zip)
- [原始 CLI 证据](evidence/cli-4.1.126)

证据中 `run/*-command.json` 记录实际参数和进程退出码，配对 `.json` 为原始 CLI 响应；`doc-*` 保留本次查询的方法签名。测试机绝对路径属于复现记录，其他机器需替换。查看工程必须保留整个 `project` 文件夹，不能只下载 `.eprj3` 清单。

工程快照包含客户端带入的库符号、封装及默认空文档，它们不是本项目原创库。`Board1_1 / Schematic1 / PCB2` 是有效试验对象；`Board1` 与 `Panel1` 为本轮流程留下的空对象，不表示额外设计成果。

## 对首版 Agent 的实现建议

1. 可开始设计统一规格与确定性 EDA 适配层：以真实库器件、精确引脚几何、Source API 和网表断言形成原理图生成路径。
2. 将产品检查拆为 Source 入参校验、真实连接检查、原理图 DRC、PCB DRC、格式校验、固件编译和实板测试，各自记录状态。
3. 将“写入已返回”“磁盘已保存”“画布已一致”“工程树已就绪”作为不同条件处理。
4. PCB 首版可以考虑受限板框、器件布局和指定走线路径；是否承诺自动布局/自动布线仍需单独立项和验证。
5. 继续补做受支持 ESP32-S3 模组及音频、供电模块的真实设计验证。本次两电阻样本不能代替这些器件的电气与布板验收。
