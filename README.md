# 主控板协同设计 Agent

[GitHub 仓库](https://github.com/384799250-create/controller-board-codesign-agent) · Skill：`controller-board-codesign`

面向已有硬件与功能需求的主控板软硬件协同设计 Skill，指导 Agent 完成硬件分析、主控选型、嘉立创 EDA 原生可编辑工程、固件适配与验证。以 **Skill + 工作流 + 工具集** 交付，通过共享规格协调电路、程序和验证。第一阶段支持 ESP32，逐步扩展其他主控平台与硬件组合。无需为每类任务预先编写固定程序，也不要求另建网页或独立模型服务。

本项目用于参加嘉立创 EDA AI 驱动硬件开发工具生态热身赛，拟选择 AI Agent 赛道。以嘉立创 EDA → 原生 BOM/立创商城 C 编号 → 嘉立创 BOM 匹配 → PCB 打样/贴片工程审核 → 实板验证为主要交付链，详见[嘉立创交付与参赛衔接](docs/jlc-delivery.md)。报名与审核状态尚未确认。

#嘉立创EDA AI生态热身赛

## 当前状态

**2026-12-16：源便携包 0.22，本机安装 0.7。** [节点内设计与讨论](docs/verification/2026-12-16-node-studio.md) · [协同设计无限画布](docs/verification/2026-12-16-studio.md) · [装配与改版比对](docs/verification/2026-12-16-pcb-assembly.md) · [板上测点与波形复核](docs/verification/2026-12-13-pcb-scope.md) · [PCB 测点与实板验收单](docs/verification/2026-12-13-pcb-bench.md) · [电路分析与工程版本](docs/verification/2026-12-13-workflow-circuit.md) · [两块嘉立创 PCB 的局部电路求解](docs/verification/2026-12-13-pcb-electrical.md) · [成品板与嘉立创温度扩展板实测](docs/verification/2026-12-13-devkit-temperature.md) · [原生工程改版实测](docs/verification/2026-12-13-native-revision.md) · [改版一致性与真实验证](docs/verification/2026-12-13-consistency.md) · [0.12 复评基线](docs/verification/2026-12-12-reassessment.md) · [目标验收表](docs/acceptance.md) · [横向工作流](docs/workflow-web.md)。以下使用仓库源码。用户只需描述目标、已有硬件或两者，示例中的结构化输入由宿主整理。

- **在节点里协作**：[原理图与 PCB 并排](artifacts/behavior/2026-12-16-node-studio/multi.png) · [器件与网络](artifacts/behavior/2026-12-16-node-studio/phone.png)。点阶段或器件直接展开详情，图钉固定对照。节点与全局讨论分开保存，宿主通过 `workflow inbox` 和 `workflow reply` 异步答复。点击“修改”才进入变更预览，方案选择节点可以直接编辑固件约定。
- **协同设计画布**：[工作流实拍](artifacts/behavior/2026-12-16-studio/workflow.png) · [硬件架构实拍](artifacts/behavior/2026-12-16-studio/hardware.png)。打开本地工作流，拖动、框选、分组、添加便签，点网络追踪板上实际端点。选中器件或阶段输入修改要求，预览要重验的阶段，确认后形成待宿主实施的请求。虚线仅表示设计提议。详见[使用方法](docs/workflow-web.md)。
- **可重复验证**：34 个 ESP32 模组可参与目录选型；S3-WROOM-1 的 N8R8、N16R8、N8R2 有真实原理图生成记录。模组底板配方采用外供电、GPIO4～7、1～4 路逻辑输出。两路案例已在嘉立创 EDA 重新生成并核对图面说明。
- **模组 + 自设计主控底板**：[mixed-controller](examples/behavior/mixed-controller/README.md) 包含嘉立创 EDA 原生可编辑原理图与 PCB、原生 BOM、立创 C 编号、贴片坐标、制造文件及配套固件。目标 PCB 文件和铜连接可重算。Wokwi 只验证配套数字行为，用户反馈仍待收集，制造审核未通过，实板未测。
- **在原工程上改版**：[N8R8 新版案例](examples/behavior/native-revision/README.md) 在原生工程副本内保留批注与 J2 锁定，修改 U1.4/6、完成 PCB ECO 和局部布线，重建 0.3.1 固件并重新实测 8/8、四路灯位和失联清零。`python -X utf8 examples/behavior/native-revision/verify.py --full` 可重算目标板和载框，用户验收仍 pending，工厂与实板未通过。
- **成品开发板 + 自设计扩展板**：[温度探头](examples/behavior/devkit-temperature/README.md) 复用 ESP32-S3-DevKitC-1-N16R8 v1.1，嘉立创原生工程是外接的 LM75B 探头。两次真实执行 0x48 → 0x49 局部改版，各保留 27 段铜线与 J1 位置锁。两版 ESP-IDF 固件均已编译，驱动和自定义 I²C 模型本地联调通过。Wokwi 未确认运行，用户未反馈，制造与实板未放行。
- **从目标 PCB 分析局部电路**：[案例与用法](examples/behavior/pcb-electrical/README.md) 从实际位号、C 编号、网表和 CAM 出发，使用 ngspice 分析 EN、掉电重启、去耦和开漏总线。两块板 22 个工况，9 个压力工况需复核。运行 `python -X utf8 examples/behavior/pcb-electrical/verify.py` 可离线复核 90,659 个采样点与同版固件。不是整板物理仿真或实测放行。
- **从横向画布看同版证据**：[工作流实测](docs/verification/2026-12-13-workflow-circuit.md) 把 PCB 检查、局部电路分析和数字自测关联起来。选择“局部电路分析”可按工况打开波形、核对求解日志和实板测点。历史版本只读，更新 PCB 后原波形不再代表新版。
- **定位实际板上的检查位置**：[生成测点和验收单](examples/behavior/pcb-bench/README.md)。按原生 PCB、Gerber 飞针导出、IPC-D-356A 和适用固件核对。四路底板 137 个位置、12 项待测；温度扩展板 25 个位置、7 项待测。支持离线图和 A4 打印；未执行实物飞针或上电。
- **把采样点对应到 PCB**：[波形与测点读数](examples/behavior/pcb-scope/README.md)。按对应计划接收同步电压 CSV，复核供电、EN、I²C，保留失败及复测。已用 22 组仿真波形回放，0 份实测。参考、仪器声明与实板结论分别记录。
- **边界**：三种硬件组合均可规划，裸芯片主板尚无同等工程实证。现有配方可拦截 UART 引脚错配、锁定排针换序和旧验收沿用；改版须提供真实基线。横向画布按依赖预览变更，工程操作由宿主执行。

## 打开温度探头工程

当前版本是 **0x49**。将[嘉立创 EDA 工程文件夹](examples/behavior/devkit-temperature/ready/project/hardware/project)整体复制到工作区，在专业版打开其中的 `.eprj3`，选择 **Schematic1 → P1 和 PCB2**。[接线与实板验收单](examples/behavior/devkit-temperature/assembly.md) · [固件及六个场景](examples/behavior/devkit-temperature/ready/acceptance.md) · [制造审核问题](artifacts/behavior/2026-12-13-devkit-temperature/manufacturing/review/production-report.md)

```powershell
python -X utf8 examples/behavior/devkit-temperature/verify.py --full
python -X utf8 examples/behavior/pcb-electrical/workflow.py kit --output work/kit-circuit-01
python -X utf8 -m codesign_agent workflow check-circuit work/kit-circuit-01
python -X utf8 examples/behavior/pcb-bench/prepare.py kit --output work/kit-plan-01 --workflow work/kit-circuit-01 --base-revision 13
python -X utf8 -m codesign_agent workflow check-bench work/kit-circuit-01
python -X utf8 examples/behavior/pcb-scope/replay.py kit --output work/kit-traces-01 --workflow work/kit-circuit-01 --base-revision 14
python -X utf8 -m codesign_agent workflow check-scope work/kit-circuit-01
python -X utf8 -m codesign_agent workflow serve work/kit-circuit-01 --port 8765
```

完整复核需要 Python、Shapely 与 Node；去掉 `--full` 仅用标准库核对归档和版本。重建流程与电路复核需要 Shapely，无需安装 ngspice。打开本机 [测点与验收计划](http://127.0.0.1:8765/?stage=bench)，从“查看板面测点与验收单”依次选 J1.3 → K04 → 线电容增加 20%。也可点“查看波形与测点读数”，选择该工况的 SCL 最短高电平，放大 3.9582 µs 区间，点 J1.3 返回板图。v1～12 是原改版记录，v13 导入电路，v14 加入计划，v15 加入回放。交付工作流另有一次真实求解，所以计划是 v15、回放是 v16。[测点波形页](artifacts/behavior/2026-12-13-pcb-scope/web/kit.png) · [温度板测点](artifacts/behavior/2026-12-13-pcb-bench/web/kit.png) · [四路底板测点](artifacts/behavior/2026-12-13-pcb-bench/web/en.png)。将 `kit` 改为 `en` 并换新目录可重建四路底板。查看[横向画布](artifacts/behavior/2026-12-13-workflow-circuit/web/overview.png)及[波形读数](artifacts/behavior/2026-12-13-workflow-circuit/web/kit.png)。

## 三个可运行案例

在完整仓库根目录执行，Python 3.10+，本轮用 3.12.10。案例 2 需要 Shapely（本轮 2.1.2，可用 `python -m pip install shapely==2.1.2` 安装）。命令均离线运行；带 `--output` 的路径每次换用新目录。它们演示三种不同能力，不能据此认定已验收三个整机产品。

**1．双路测量接口：从未指定模组的需求选型，并复核已生成的[嘉立创 EDA 原生原理图](artifacts/behavior/2026-12-13-consistency/n8r2/project)及 BOM。**

```powershell
python -X utf8 tools/recheck-20261212.py
```

预期退出 0：`offline_evidence=consistent`，N8R2（C2913204）、11 器件、8 网络。会重新选型、规划并核对新旧两组各 20 份文件。原始图面误标四路，修正版本 `corrected.misleading_four_output_caption=false`；实际 A 接 J2.2、B 接 J2.4，J2.1/3 未连接。[重新调用嘉立创 EDA 的条件及命令](docs/verification/2026-12-12-reassessment.md#regenerate)。

**2．四路控制板：从原生 PCB 和制造文件重算导通、隔离与孔注册。**

```powershell
python -X utf8 -m codesign_agent pcb-test examples/behavior/mixed-controller/pcb-test/ready/project/board-test/pcb-test-manifest.json --output work/demo-pcb-01
```

预期退出 0：`pcb_connectivity_checks_passed`，13 器件、79 焊盘、189 线段、58 过孔；CAM 检查 10 网、50 个有网接触点、70 个镀通孔。只适用于该板和已验证的文件格式。

**3．异常规格：缺参、引脚冲突、供电超限和电压冲突时停止导出。**

```powershell
python -X utf8 tools/run-spec-examples.py
```

预期检查器退出 0，`all_expected_behaviors_observed=true`。六份输入中两份正常导出，四份按预期阻断；[逐项期望及退出码](examples/specs/expected.json)。

<details>
<summary>早期开发记录（各条的版本与限制按当时的工作阶段保留）</summary>

2026-12-07补充：用户要求测试嘉立创EDA生成的**目标PCB**。新增[目标PCB测试](docs/pcb-testing.md)和`pcb-test`受限适配器，直接核对原生PCB/焊盘/走线/过孔/板框与导出，并重新计算CAM导通/隔离；数字测试台从实际PCB网络生成。本例13器件、79焊盘、189线段、58via；10网/50有网接触点/70孔检查通过，PCB派生Wokwi测试台实际8/8通过。交付快照位于`examples/behavior/mixed-controller/pcb-test/ready`，源包0.10，安装版仍0.7。[本轮证据](docs/verification/2026-12-07-target-pcb.md)。

Wokwi不能直接导入eprj3/epcb2进行整板物理仿真。当前提供实际PCB/CAM检查、理想无源网络计算及对应数字行为测试，完整整板电气/物理仿真仍未实现，用户反馈pending，工厂/实板未放行。旧0.9开发板演示保留为固件接口证据，不能作为目标PCB验收。

截至 2026-12-06，CLI 最小工程能力验证、规格校验、ESP32 模组选型与受限原理图生成路径已完成；新增 Skill 初版入口、任务工作流与便携工具包。完整自然语言到软硬件交付的行为验收尚未完成。

- 已完成：在嘉立创 EDA 专业版 `4.1.126.e878aa07` 上，通过真实 CLI 创建两电阻测试工程，验证原理图连接、BOM/网表/图片导出、PCB 导入/放置/简单走线/板框、DRC、Gerber、增量改名和保存重开。
- 已修复：为 `4.1.126.e878aa07` 的已知稀疏配置记录添加工程兼容补全，PCB 严格格式检查由 5 error 变为 0 error、0 warning；重开与实际编辑保存后仍通过。原始输出和修复审计均保留。
- 已记录限制：修复只验证了上述版本与样本；探针阶段未验证自动布局、自动布线、复杂电气约束和实板功能；本轮混合案例另已实际执行本地嵌入式布线，其他限制仍保留。
- 新增规格检查入口：统一记录硬件、来源、功能与固件接口；检测缺参、引脚重复、电压/预算冲突并输出共享契约。提供 15 项测试及 6 个可运行合成案例。
- 基础 EDA 适配器：从 N8R8 的外接稳压供电 GPIO 接口原型起步；由规格生成可编辑原理图、BOM、网表和图片，执行完整连接比对、严格 DRC、格式检查与重开复验。GPIO4 改 GPIO6 的独立生成已纳入验证。
- 新增选型入口：依据官方手册比较经典 ESP32、C3、S3 的 34 个准确模组型号，检查容量/天线/供电/温度/引脚并给出主推荐/备选的优势、取舍及分项验证状态；可明确选择未实板测试的合适型号，再进入适配。缺参或并列时列出确认问题，价格按有效输入报价判断。选型支持与原理图生成支持分别记录。
- 新增运行时匹配：已核实的 PCB 天线 S3-WROOM-1 系列可复用一套规则，按选定型号实时查库、检查全部逻辑脚和封装几何后生成。N16R8 冷/热缓存生成及 N8R8 回归已通过；其他系列候选尚未全部实测。
- Skill 入口：[controller-board-codesign](skills/controller-board-codesign/SKILL.md)，指导宿主理解需求、查资料、编写规格、分配并执行设计任务；工具通过桥接脚本调用。结构和调用验证与完整行为验收分开记录。
- 新增受限行为案例：宿主从自拟自然语言基准完成选型、v0.2 规格和真实 EDA 生成，四路 GPIO 接口的 9 器件/10 网络、严格 DRC、保存重开和交付副本重开通过；格式 0 error/1 warning/1 info。该自执行案例只覆盖“产品目标 + 仅硬件 + 无参考固件”，不是独立盲测或完整软硬件产品验收。
- 新增协同案例：四路接口增加10k下拉，完成新写UART/GPIO控制、非法帧恢复与5000ms超时固件，真实ESP-IDF 5.4.0交叉编译成功，并核对实际SDK配置与EDA网表。已产生目标BIN/ELF，未烧录或实测。
- 新增只读参考案例：固定 ESP-IDF Basic Console v5.4 的实际提交与28份原始文件，按默认UART配置追溯源码、SDK/SoC到GPIO43/44实际网表，完成13器件/10网络原理图、严格DRC及重开；未生成、修改或编译参考固件。结论仅适用于记录的配置条件。
- 新增参考固件适配案例：以Basic Console不可变原件建立本轮可修改副本，新增四路控制台命令，记录停用睡眠命令/分区与本地依赖差异；真实ESP-IDF构建和原理图检查通过。四种固件/参考组合各有受限证据，尚非完整产品验收。
- 新增变更同步：changes/--baseline比较真实前版，阻断准确型号/组件ID/锁定声明冲突；通道1/3交换GPIO的实际案例同步新原理图、固件头文件、接口表和真实构建，前版产物不继承为新结果。
- 新增混合交付：[mixed-controller](examples/behavior/mixed-controller/README.md)从固定排针、未定主控实际推荐N8R8，完成13器件/10网原理图、参考应用副本的真实构建及两层PCB；详细PCB DRC、严格格式/重开、制造文件、独立Gerber铜连通和钻孔注册检查通过。实板not_run；仅此有限逻辑板，非通用PCB生成器。
- 新增嘉立创在线匹配：6种准确MPN/C编号/封装与每板13个位号实际回读通过，现货6/未匹配0；修复BOM备料入口把CSV表头当物料的兼容问题，保留失败记录。标准型加工拼板批准、CPL方向及工程审核仍待完成，未下单或付款，见[本轮实录](docs/verification/2026-12-06-jlc-bom.md)。
- 新增加工载框：[80×88mm单板载框方案](docs/verification/2026-12-06-jlc-panel.md)含8mm工艺边、MARK/NPTH/天线窗口/桥位、名义CAM与平移坐标；原板铜层/70孔/13器件保持，156项Python回归通过。尚未工厂刀具/夹具/分板批准，未建EDA载框工程或运行其DRC，不是生产放行。
- 新增制造审核/定版：`production prepare/check/freeze`绑定文件字节、BOM/CPL及工厂/本地审核记录，比较改版与坐标平移，阻断旧批准、未关闭问题及工程提案直接投产。便携Skill源版本0.8，文档见[制造审核与定版](docs/production-review.md)；当前真实案例按预期阻断，尚无工厂批准。本机安装0.7保持，测试夹具的快照不作为生产放行。
- 新增Wokwi配套用户仿真验收（便携源0.9）：硬件主交付继续是嘉立创EDA原生可编辑工程，用于嘉立创比赛；候选绑定完整JLCEDA工程/网表/准确C编号、对应固件、模型、场景与哈希。mixed-controller内含自定义UART测试仪器，C→WASM真实编译、独立正负向测试、离线图检查及网页真实8/8 UART/GPIO向量通过，另实际操作四路按键与查询/清零。CLI缺WOKWI_CLI_TOKEN未运行，不冒充CLI通过；用户反馈保持pending。未覆盖的物理行为、嘉立创制造审核和实板独立保留，本机安装0.7未更新。见[仿真工作流](docs/simulation.md)。
- 尚未完成：广泛Skill行为验收、其他系列工程适配、通用固件路径、多产品PCB与实板验证；一例构建成功不代表所有组合已支持。
- 当前阶段只做 ESP32；STM32 留待后续开发。
- 机器猫仅在后续验证阶段使用，不参与当前架构、数据格式和器件范围设计。
- CLI 探针和规格模块案例不等于完整产品 Agent，也不代表已完成三个正式端到端产品验收案例。

</details>

## 解决的问题

用户提供现有模块或设备、希望实现的功能，以及供电、空间和成本等约束。Agent 识别未知参数，提出必要的资料或测量要求，形成结构化设计规格，再调用工具生成工程、检查一致性，并跟踪验证结果。

已有固件源码不是必需输入。参考源码、参考电路和器件资料可用于减少重复开发。

入口包括已有硬件、只有产品目标，以及部分器件已锁定的混合输入。先核实或推荐整机硬件组合，再形成主控、供电和接口方案。是否生成固件、是否参考源码、是否允许修改参考源码独立记录：只做硬件也可参考源码，没有源码也可开发固件；未约定修改权限按只读处理。

最新工作流与 JSON v0.2 已加入这些入口及选项，并将共享接口从固件产物配置中分离，兼容旧 v0.1 输入。四种合成组合见 [工作流规格示例](examples/workflow/README.md)。流程/规格阶段之后，已补受限硬件自执行、一例新写固件真实构建，以及只读参考源码的仅硬件案例；完整产品行为与更多组合仍待验收。

## 目标工作模式

| 模式 | 目标交付 |
| --- | --- |
| 仅硬件设计 | 自设计部分的嘉立创 EDA 原生可编辑工程、BOM、引脚表及接口说明 |
| 适配现有固件 | 与指定固件接口要求匹配的硬件及兼容性报告 |
| 软硬件协同设计 | 硬件工程、完整固件工程、构建配置、测试与说明 |

以上是产品目标。首版只覆盖经过明确约定的器件与功能组合，具体范围见 [首版范围草案](docs/scope.md)。原理图、PCB、制造文件、编译和实板测试分别记录状态。

## 后续验证案例

GameBud 汤姆猫智能玩偶的主控替换仅作为未来验证案例。当前 Agent 设计独立推进，不以该设备的功能、内部器件或拆机进展决定架构和支持范围。

目前依据为用户提供的商品截图：卖家称配对页面失效，图片可见眼部发光。服务器是否停服、内部器件型号、音频与动作机构、供电与充电方案均未独立验证。小智等开源项目可作为可选框架或参考实现，不是必需输入。

## 开发顺序

1. 已完成：CLI 最小工程读写、连接回读、规则检查与导出验证。
2. 已完成：统一设计规格与声明层校验模块；使用通用合成数据验证。
3. 已完成受限版本：独立选择真实模组和基础电路模块，接通规格到原理图的生成路径；器件扩展继续按配方单独验证。
4. 已建立Skill入口与任务流程；完成受限硬件自执行与一例协同固件构建，继续更多组合和完整产品行为验收。
5. 已实现受限需求变更与混合输入实际交付；继续形成至少三个可复现的完整产品案例。
6. 已完成逻辑底板与温度扩展板两类原生 PCB、制造文件和增量改版。继续验证电路边界、配套数字交互和实际制造条件；按实物到位情况执行实板验证。

官方流程为测试 CLI、报名立项、审核通过后开发与最终提交。当前记录为立项准备，不表示已报名或通过审核。

## 文档

- [首版范围草案](docs/scope.md)
- [Skill 与工具架构](docs/architecture.md)
- [Skill 入口与宿主任务工作流](skills/controller-board-codesign/SKILL.md)
- [Skill 安装、调用与验证](docs/skill-workflow.md)
- [统一设计规格 v0.1 / v0.2 与命令行用法](docs/specification.md)
- [自然语言到四路接口原理图：受限自执行验证](docs/verification/2026-12-06-natural-language-hardware.md)
- [设计版本比较与基线锁定](docs/changes.md)
- [需求变更同步案例](examples/behavior/change-sync/README.md)
- [变更同步验证报告](docs/verification/2026-12-06-change-sync.md)
- [参考固件适配：Basic Console及实际构建](examples/behavior/reference-console-adapt/README.md)
- [参考固件适配验证报告](docs/verification/2026-12-06-reference-console-adapt.md)
- [只读参考 Basic Console：仅硬件案例与限制](examples/behavior/reference-console/README.md)
- [只读参考源码到真实硬件：验证报告](docs/verification/2026-12-06-reference-console.md)
- [四路逻辑接口案例与复现](examples/behavior/logic-output-4/README.md)
- [四路UART软硬件协同案例与构建](examples/behavior/logic-output-4-codesign/README.md)
- [四路协同固件：实际构建与失败修正证据](docs/verification/2026-12-06-firmware-codesign.md)
- [ESP32 模组选型与工程交接](docs/module-selection.md)
- [主推荐、备选与选择后验证](docs/verification/2026-12-06-recommendations.md)
- [选型验证报告（2026-12-06）](docs/verification/2026-12-06-module-selection.md)
- [运行时型号匹配与系列电路复用](docs/runtime-matching.md)
- [运行时匹配验证报告](docs/verification/2026-12-06-runtime-matching.md)
- [受限原理图生成与使用范围](docs/schematic-generation.md)
- [原理图生成验证报告（2026-12-06）](docs/verification/2026-12-06-schematic-generation.md)
- [打样前工艺复核与送厂准备](docs/verification/2026-12-06-manufacturing-review.md)
- [PCB/制造交付工作流](docs/pcb-delivery.md)
- [混合输入与PCB实际报告](docs/verification/2026-12-06-mixed-controller.md)
- [目标验收表](docs/acceptance.md)
- [开发记录](docs/devlog.md)
- [CLI 环境预检报告（2026-12-05）](docs/verification/2026-12-05-cli-preflight.md)
- [CLI 能力验证报告（4.1.126）](docs/verification/2026-12-05-cli-capabilities.md)
- [PCB 配置兼容修复与回归验证](docs/verification/2026-12-05-cli-config-repair.md)
- [规格校验模块验证（2026-12-06）](docs/verification/2026-12-06-spec-checker.md)
- [CLI 回读复验脚本](tools/cli-probe/README.md)
- [测试案例规划](examples/README.md)

## 安装与复现

**以 Skill 使用**：按 [安装与调用说明](docs/skill-workflow.md)打包，将完整 `controller-board-codesign` 目录安装到宿主技能目录。向宿主描述需求，例如：

> 使用 $controller-board-codesign，根据这份需求比较合适的 ESP32 型号，说明备选取舍，并按约定完成硬件设计与验证。

用户不必手写 JSON；宿主按 Skill 组织工具输入。以下命令也可直接使用确定性工具，不经过模型理解。

需要 Python 3.10+，在仓库根目录运行；规格模块仅使用标准库，无需安装依赖：

```powershell
python -m codesign_agent validate examples/specs/normal.json --output work/spec-normal
python tools/run-spec-examples.py
python -m unittest discover -s tests -v
```

`--output` 使用新的目录，避免覆盖旧结果。正常输入输出检查报告、共享设计契约与接口表；缺参或冲突只输出问题报告。参数与退出码详见 [规格说明](docs/specification.md)。以上三个命令不调用模型、生成 EDA 或编译固件。

选型、真实器件规划与工程生成另有入口：

```powershell
python -m codesign_agent select examples/selection/s3_memory.json --output work/s3-selection
python -m codesign_agent plan examples/hardware/s3_gpio_breakout.json --selection examples/selection/s3_memory.json --output work/s3-plan
python -m codesign_agent generate examples/hardware/s3_gpio_breakout.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/s3-generated
```

`--cli` 改为本机实际安装路径；当前配方仅验证 `4.1.126.e878aa07`，其他版本会阻断。生成需要本机嘉立创 EDA 专业版和可用系统库，详见[使用说明](docs/schematic-generation.md)。

也可按 [CLI 复验说明](tools/cli-probe/README.md)打开已有测试工程并执行真实回读与规则检查。Skill 入口已经建立，完整端到端行为仍待验收；不得以指令文本、预设输出或历史结果替代实际工程执行。

## 验证原则

工程规则通过不等于整机功能正确，编译通过也不等于实板可运行。连接一致性、电气约束、ERC/DRC、固件编译和实板功能须分别记录执行证据。布线未完成或 DRC 未通过的工程不得标记为可直接生产。

## 赛事与工具来源

- [官方赛事主页](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
- [赛事宣传文章](https://mp.weixin.qq.com/s/_Agu0EXuGkuXh7V4aiF5vQ)
- [嘉立创 EDA CLI Skill](https://github.com/easyeda/easyeda-cli-skill)

2026-12-12 复核的报名立项与作品提交时间为 2026-12-03 至 2027-02-12。具体规则以官方最新页面为准。


## 硬件组合与可视开发流程（0.11）

0.12按用户要求将开发流程改为水平展开的横向画布，支持拖动、滚动、缩放、适应画布、定位所选；详情面板按需展开/收起。阶段依赖、历史记录和独立验收状态保持，详见[布局验证](docs/verification/2026-12-08-horizontal-canvas.md)。该阶段源便携包0.12，本机安装仍0.7。

真实产品不默认全部定制。新增[三种硬件组合规则](docs/hardware-delivery.md)：成品开发板+扩展板、模组+底板、裸芯片+主板；自设计部分交付嘉立创EDA原生可编辑工程，购买板型号/版本、连接和装配单独记录。现有EDA生成器仍是受限ESP32模组路径，不把组合选择称为已实现通用裸芯片/开发板生成器。

新增可选[本地网页流程图](docs/workflow-web.md)，读取真实阶段/产物/阻塞/历史；修改任一阶段保留版本、预览影响并标待复核，宿主继续实际工程操作后导入结果。电路/固件并行，Agent、用户、工厂、实板独立。`python -m codesign_agent workflow serve <项目流程目录> --port 8765`打开本地工作台，无独立模型服务。真实mixed-controller种子在`examples/workflow-project/ready`，先复制再用。源包0.11，本机安装仍0.7。
