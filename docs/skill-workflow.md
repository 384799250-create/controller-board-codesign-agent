# Skill 安装与调用

产品由 Skill 指令、宿主任务工作流和确定性工具组成。版本化源入口在 `skills/controller-board-codesign/`；源目录借用仓库代码，发布时打包为自带 runtime 的完整 Skill。不要只把 SKILL.md 复制给另一台机器。

## 打包与安装

在仓库根目录运行，使用尚不存在的目标：

```powershell
python tools/package-skill.py --output dist/controller-board-codesign --archive dist/controller-board-codesign.zip
Copy-Item -LiteralPath dist/controller-board-codesign -Destination "$env:USERPROFILE/.codex/skills/controller-board-codesign" -Recurse
```

复制前检查目标不存在；已有安装应先检查差异再更新，避免覆盖用户修改。Skill 默认可被自动发现，也可明确用 `$controller-board-codesign` 调用；具体加载时机由宿主决定。

包包含 Skill、Python/JSON/JS 工具、文档、示例及目录引用的两份历史生成摘要。没有凭证、运行缓存、SDK、EDA 安装程序或完整历史大工程。`package-manifest.json` 对包内文件逐项记录 SHA256；`core_base_commit` 只代表源历史基点，未提交文件由实际哈希标识，不冒充旧提交内容。

Python 3.10+ 即可执行校验/选型/规划。真实生成另需已验证版本的 EDA 和可访问系统库。包不是模型、后台服务或 EDA 安装器。

## 从项目目录调用

```powershell
$skillRoot = "$env:USERPROFILE/.codex/skills/controller-board-codesign"
python "$skillRoot/scripts/run_tool.py" locate
python "$skillRoot/scripts/run_tool.py" --help
```

`locate` 返回实际资料/示例路径。将需求文件放在用户项目里，以新的输出目录调用 select、validate、plan 或 generate，参数与原工具一致。相对路径以当前项目目录为准，桥接不切换目录。

在对话中可说：

> 使用 $controller-board-codesign，先从我的需求整理已知和未知条件，比较合适型号；如果现有适配器不足，说明并完成所需研究或实现，再记录实际验证。

这段话是使用方式示例，不是已完成的端到端实测。宿主负责理解与执行，不要求用户手写 JSON。

## 名称迁移（2026-12-06）

项目统一为「主控板协同设计 Agent」，Skill 从 `esp32-codesign` 改为 `controller-board-codesign`，GitHub 仓库从 `esp32s3-codesign-agent` 改为 `controller-board-codesign-agent`。第一阶段工具仍支持 ESP32；改名不扩大实际通过验证的范围。

已有旧 Skill 安装应先保存自定义改动，再安装新包，并将旧目录移出技能目录，避免重复发现；本机旧安装备份至 `.codex/backups/skills/`。历史验证记录保留当时名称、路径和哈希，旧源码路径应在对应历史提交中查看。

## 验证层次

结构校验验证 Skill 命名/元数据；包测试验证运行代码、资料完整性、哈希、退出码和跨目录调用。它们不能证明选型推理、固件开发或自然语言到 EDA 行为正确。

下一阶段按独立通用需求保存原始输入、宿主/模型信息、生成的规格、工具动作与实际产物，验证完整行为链。固件、PCB、实板按实际执行分别记账。当前阶段报告见 [Skill 工作流验证](verification/2026-12-06-skill-workflow.md)。

## v0.2 工作流与规格（2026-12-06）

Skill 已明确已有硬件、只有产品目标和混合入口，并独立处理固件交付、源码参考和修改约定。工具同时接受 v0.1 与 v0.2；新详细规格的共享绑定独立于固件产物，旧输入不自动迁移。包版本更新为 0.2，宿主无需固定脚本或子 Agent 才能执行开放设计。

此阶段落实流程、数据表达和检查，未新增真实 EDA/固件/PCB/实板验收。见 [本阶段验证报告](verification/2026-12-06-workflow-options.md)；完整行为案例继续待执行。

## 包0.3与四路固件案例（2026-12-06）

后续已完成一例四路UART/GPIO新写固件、真实ESP-IDF构建和对应输出下拉原理图。包0.3增加案例C源码、头文件、CMake/PlatformIO/SDK默认配置及复核脚本，排除.pio/build缓存；不携带SDK、工具链或完整历史工程。旧案例文档保持验证当时的包说明，以本节描述当前打包范围。

本机旧0.2清单66项未发现自定义改动，备份至 `C:/Users/Administrator/.codex/backups/skills/controller-board-codesign-2026-12-06-before-firmware-v03` 后更新。新清单93项哈希一致，源/安装结构校验、安装后扩展规划通过。包ZIP SHA256为 `43bad32f0a06682b330de4756fd10ee66876ef5c3afafa1ed8d774bc504c5103`，在本节/开发记录追加前构建，字节身份以清单为准。

案例报告见[真实固件构建验证](verification/2026-12-06-firmware-codesign.md)。源规格仍为v0.2；包版本0.3不等于新数据格式，也不扩大实板/PCB通过状态。

## 包0.4与只读参考案例（2026-12-06）

包0.4增加Basic Console只读参考/仅硬件案例输入、宿主分析、限定复核器与工作流说明。便携包不含28份上游快照或完整EDA证据，离线复核需本仓库证据或完整案例交付；不能以缺少证据的便携包单独声称复验通过。

更新前检查本机0.3清单93项及额外文件，完整备份至 `.codex/backups/skills/controller-board-codesign-2026-12-06-before-reference-v04`。包的实际文件和源码基点由package-manifest.json记录；打包后阶段收尾证据另存，不改写历史包。安装、结构校验、仓库外validate/plan及哈希核对见 `artifacts/behavior/2026-12-06-reference-console/installation.json`。具体案例范围见[只读参考验证报告](verification/2026-12-06-reference-console.md)。

## 包0.5与参考固件适配（2026-12-06）

包0.5增加reference-console-adapt示例、本地参考组件和实际适配源码，纳入Kconfig.projbuild、LICENSE及.patch；包仍排除SDK/工具链/.pio缓存和完整阶段证据。新增包测试检查这些构建必需文件与适配父规格的独立选择。数据格式仍为v0.2。

本机0.4清单100项核对后完整备份至 `.codex/backups/skills/controller-board-codesign-2026-12-06-before-adapt-v05`，再以清单最后写入方式更新。源/安装结构、仓库外validate/plan、包清单与ZIP结果见本阶段installation.json。报告见[参考固件适配验证](verification/2026-12-06-reference-console-adapt.md)。

0.5最终包包含.gitignore显式点文件匹配，141项清单；首次139项包因该文件遗漏未通过安装后源码清单复核，原包与失败证据保留。完整0.4备份与首次0.5备份分别留存，最终安装和ZIP字节身份见本阶段installation.json、packaging-repair.json。

## 包0.6与需求变更（2026-12-06）

新增changes命令、validate/plan/generate --baseline、版本比较文档和change-sync案例/头文件同步工具。包0.6包含原版/候选基线和源代码，排除SDK/.pio缓存/完整证据。旧输入不改写，新调用须由宿主传入实际前版；保护不是自动读取任意历史。

更新前检查本机0.5清单141项及额外文件，完整备份至 `.codex/backups/skills/controller-board-codesign-2026-12-06-before-change-v06`。最终包文件数、安装/结构/仓库外比较与实际产物复核在本阶段installation.json和installed-smoke。参见[变更同步验证](verification/2026-12-06-change-sync.md)。

## 包0.7与混合输入/PCB制造

新增mixed-controller和docs/pcb-delivery.md，完整记录锁定排针、主控推荐到实际原理图/可选固件副本/PCB制造任务。包纳入examples中的.js及4.1.126配置修复工具，保持排除SDK/工具链/.pio/大工程。独立Gerber检查另需shapely，不影响标准库核心工具。完整证据另交付，便携Skill不能在缺少实际证据时自行声称通过。安装前核对0.6的187项清单及额外文件并完整备份，更新清单最后写入；实际身份与安装/仓库外检查见本轮installation.json。

## 包0.9与配套用户仿真

源包0.8的制造审核/定版工具之后，本阶段0.9新增`simulation prepare/check/observe`、模型覆盖与用户反馈工作流、UART测试仪器C/WASM/独立测试，以及可运行Wokwi交付快照。硬件主交付明确为嘉立创EDA原生可编辑工程，用于嘉立创比赛；Wokwi不替代工程、准确C编号/BOM、PCB/制造与工厂审核。

本例有意在`runtime/examples/behavior/mixed-controller/simulation/ready`纳入完整JLCEDA工程子文件、BIN/ELF、模型及真实Agent网页运行证据；用受限白名单排除SDK/CLI/token/构建缓存和无关历史大工程。`simulation check .../ready/session.json`预期返回1：Agent已实际通过，用户仍pending，有11项物理行为未覆盖，不能视为整板/制造通过。文件哈希及仓库外运行见包清单和[实际报告](verification/2026-12-06-wokwi.md)。

本机安装仍为0.7/227项清单，本阶段未自动升级。新0.9便携包可以从任意项目目录调用，不要求覆盖安装版；正式替换安装时先核对用户改动并备份，不能把新包交付冒充安装完成。


## 包0.10与目标PCB测试（2026-12-07）

新增pcb-test、simulation 0.2、pcb-testing文档及`mixed-controller/pcb-test/ready`。便携包受限纳入本例原生工程、CAM ZIP、真实焊盘/铜层SVG/PNG、对应BIN/ELF和新Agent证据，排除SDK/CLI/token。`simulation check`预期1（用户pending/C1～C3未覆盖）；`pcb-test .../project/board-test/pcb-test-manifest.json --output <新目录>`需shapely，可在仓库外实际重算，预期0只表示有限PCB连接检查通过。完整整板电气/物理仿真没有实现，工厂/实板仍待办。

本轮测试对象已改为嘉立创生成的PCB，保留原生BOM/准确C编号、PCB/制造审核主链和跨主控/固件独立选项。源包0.10与本机安装0.7/227项分别报告；没有隐式升级安装。旧0.9工程/观察保留历史范围，新证据另存。见[报告](verification/2026-12-07-target-pcb.md)。


## 包0.11与硬件组合/网页流程

纳入workflow项目记录/HTTP服务、HTML/CSS/JS与真实记录种子、硬件组合和网页文档。包外可重建真实案例流程和检查证据，无模型服务/SDK安装依赖。网页选择与修改是宿主工作入口，现有ESP32模组EDA路径不因三种组合字段而变成通用裸芯片生成器。安装Skill仍0.7/227项，未隐式升级，旧0.10及更早包保持原样。


## 包0.12与横向画布

本阶段仅更新网页布局资源为水平工作流、缩放/平移/定位和按需详情；底层阶段/工程证据保持。包仍支持仓库外运行，不覆盖安装0.7。已有0.11包保留。

## 0.13～0.15 可移动验证

0.13 统一端点与改版失效，0.14 加入 N8R8 原生改版和新镜像证据，0.15 增加准确成品板配嘉立创扩展板的完整路径。安装版仍为 0.7；请显式调用新包。打包工具只按白名单带入原生工程与二进制，温度案例证据另核对 SHA256.json 中 portable 子集。SDK、开发工具和完整调试记录另存。

在解压后的 controller-board-codesign 目录执行 `python -X utf8 runtime/examples/behavior/devkit-temperature/verify.py`。基础复核只用标准库；加 `--full` 需要 Shapely 和 Node，Pillow 可选。重建工程、重新编译和浏览流程分别见[案例说明](../examples/behavior/devkit-temperature/README.md)。不要只复制 .eprj3，或把重编译镜像放进原来的验收包。
