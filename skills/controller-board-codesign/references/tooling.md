# 可复用工具入口

Python 3.10+，核心规格/选型/原理图工具仅依赖标准库。混合案例的独立Gerber几何检查另需shapely；按任务确认环境，不自动安装。以 Skill 的绝对路径运行桥接脚本；不依赖仓库作为当前目录，不安装到用户项目中：

```text
python <skill>/scripts/run_tool.py locate
python <skill>/scripts/run_tool.py --help
python <skill>/scripts/run_tool.py select <request.json> --output <new-output-dir>
python <skill>/scripts/run_tool.py validate <spec.json> --output <new-output-dir>
python <skill>/scripts/run_tool.py plan <spec.json> --selection <request.json> --choose-model <exact-model> --output <new-output-dir>
python <skill>/scripts/run_tool.py generate <spec.json> --selection <request.json> --choose-model <exact-model> --cli <detected-cli-path> --cache-dir <project-cache-dir> --output <new-output-dir>
```

`locate` 返回当前 runtime、docs 和 examples 路径。开发仓库中脚本使用仓库工具代码；发布包使用自身 runtime。输入、输出和相对缓存路径均相对于调用者项目目录，脚本不切换工作目录。输出目录必须新建，退出码原样保留。

按需阅读 runtime 下的资料：

| 任务 | 文档与示例 |
| --- | --- |
| 规格与状态/来源 | docs/specification.md；新任务用 v0.2，examples/workflow 展示入口与独立选项；examples/specs 保留 v0.1，均为合成测试，不当作真实设计 |
| 准确型号选型/主备方案 | docs/module-selection.md；examples/selection/s3_memory.json |
| 系列规划与实时匹配 | docs/runtime-matching.md；examples/hardware/s3_n16r8_gpio.json |
| 生成、规则与输出 | docs/schematic-generation.md；examples/hardware/s3_gpio_breakout.json |

示例只供理解格式。真实项目由 Agent 根据当前输入建立自己的资料与规格。

## Wokwi配套验收

测试实际生成PCB优先读 `docs/pcb-testing.md`，用 `pcb-test <manifest> --output <new-dir>`实际解析原生板、焊盘/走线/过孔并重新做CAM连通/隔离检查（本例适配，需shapely）；`pcb-test/ready`包含对应可复核包。视图为真实CAM静态图，不冒充PCB物理仿真。simulation 0.2绑定该板和PCB派生接线；0.1保持固件接口演示语义，不能升格为PCB验收。完整整板电气模型仍未实现。

读取 `docs/simulation.md` 与本Skill的 `references/simulation.md`。`simulation prepare/check/observe` 管理绑定嘉立创EDA原生工程、网表/引脚、固件、模型、场景及实际观察的快照；不运行Wokwi或代签用户。现成 `examples/behavior/mixed-controller/simulation/ready/project` 可用Wokwi打开，完整快照的 `session.json` 可在仓库外检查；其用户pending/未覆盖项导致exit1是预期状态。包0.9有意加入本例的BIN/ELF、项目内WASM与完整嘉立创原生子文件，未带SDK/CLI/token；其他历史大工程仍不随包。自定义UART测试仪器网页8/8向量已实际执行，不扩大成I2C/SPI/实物传感器验证。

## 当前确定性能力（2026-12-06）

- 规格兼容 v0.1，新增 v0.2 的两类入口/混合输入、锁定器件、固件交付、源码参考与修改约定；共享接口与固件配置分开，硬件模式保留参考关系。单版仅检查声明，不自动核实源码或获得修改权限；跨版本锁定用changes/--baseline，须提供实际前版。
- 目录比较 34 个准确 ESP32 订货型号，涵盖经典 ESP32、C3、S3。主推荐与备选受同样硬约束；可选择未实板验证型号。未列目录不代表市场不存在。
- 9 个 PCB 天线 ESP32-S3-WROOM-1 配置可尝试系列规则；只有 N8R8、N16R8 做过实际 EDA 端到端验证。1U、R16V、C3、经典系列等暂无该生成配方。
- 当前电路为外接 3.0–3.6V 稳压、至少 500mA 供电能力，EN RC、启动上拉、去耦、供电/复位/启动与 UART 排针，以及 GPIO4–7 的 1–4 路数字输出接口原型。非完整产品板。
- `plan` 不启动 EDA，也不确定 U1 的 CAD 身份；`generate` 实时匹配器件、全部逻辑脚与封装几何，生成工程/BOM/网表/PNG，回读网络、严格 DRC、格式和关闭重开。
- 本阶段实际格式结果为 0 error / 1 warning（缺省 CANVAS）/ 1 info（跨文档引用）；严格原理图 DRC 通过单独记录。
- 可按 examples/behavior/logic-output-4-codesign/hardware.json 的显式拓扑，为每路输出增加一个精确 C25804 10k 下拉，保留所有器件/引脚/电流预算；实际 EDA 验证含 N16R8 及后续 mixed-controller 的 N8R8、四路，13 器件/10 网络。其他拓扑仍拒绝，不是任意被动器件工具。
- 宿主已完成一个无参考应用源码的四路 UART 固件案例（ESP-IDF 5.4.0/PlatformIO 6.1.18），含真实GPIO/UART驱动、主机逻辑测试与目标构建。源码/配置在 examples/behavior/logic-output-4-codesign/firmware；不代表已有通用固件生成器或任意需求已验证。包不含SDK、工具链或历史大工程；该无参考案例未做PCB或实板；后续mixed-controller另有PCB证据，实板仍未执行。
- 只读参考源码、仅硬件案例在 examples/behavior/reference-console：固定ESP-IDF Basic Console提交，静态核对ESP32-S3默认UART配置与新工程，28份参考文件哈希不变。USB、自定义UART及其他配置不继承结论；参考固件未生成/修改/编译。verify.py是该案例的离线复核器，需仓库/交付包中的完整证据，不是通用C/Kconfig解析器。

这些是已有工具的边界，不是禁止 Agent 承接其他 ESP32 设计任务的规则。

## EDA 环境与操作

真实生成需要嘉立创 EDA 专业版、可访问的系统库及 HALF_OFFLINE 本地文件工程模式。当前适配器仅验证客户端 4.1.126.e878aa07，不硬编码用户安装路径，不自动切换软件模式。其他版本先核实兼容性再扩展，不能只去掉版本门禁。

使用额外 EDA API 时，若环境有官方 easyeda-cli-skill，读取相关流程；否则以已安装 CLI 的帮助、API 文档和实际响应为依据。不要猜接口。Source 写入落盘、图页就绪、画布一致分别等待，最终保存并重开回读；只关闭任务自己创建的会话。失败或超时保留响应并核实状态，不能盲目重放有副作用的命令。

CLI 的历史通过和包内摘要报告只供追溯；新项目须重新执行其要求的检查。包内保留目录引用的两份历史 generation-report 原始字节及哈希，不包含历史大工程全集；完整历史证据在项目仓库。

## 参考固件适配案例

examples/behavior/reference-console-adapt保留真实Basic Console并新增board_set/board_status/board_clear；在新工作副本中允许修改，历史28份参考原件保持不变。保留help/系统/Wi-Fi/NVS，不注册可改GPIO的睡眠命令；不含前例5000ms超时。实际ESP-IDF目标构建与13器件/10网络原理图已执行，4MiB/DIO/40MHz、PSRAM未启用；16MiB物理容量分别记录。upstream-map.json及adaptation.patch记录来源和变更。复核需仓库或完整交付证据，PCB/实板未执行。

## 需求变更

`changes <new-spec> --baseline <previous-spec> --output <new-dir>`列出锁定冲突和受影响绑定/复验任务。validate、plan、generate可加同一--baseline，在EDA前阻断冲突。运行细节见runtime/docs/changes.md，案例examples/behavior/change-sync；sync_interfaces.py只为本例同步GPIO头文件。新工程重生成与目标构建后再验收，不宣称无损增量修改或通用固件变更传播。

## 混合输入与PCB制造

工程审核和生产定版使用`production prepare/check/freeze`，详见runtime/docs/production-review.md。核心仅标准库；prepare接宿主生成的候选清单，--baseline使用真实前版review.json；check比较准确BOM/平移归一CPL与文件哈希并核对版本绑定的证据；freeze只封存记录完整的准确字节。它不认证工厂身份或批准工程，依赖宿主读取真实资料和执行检查。无工厂回复/最终稿时交付pending报告，不将合成样例当已投产。

制造案例另有manufacturing/prepare_panel.py与panel-plan.json：从准确原fabrication.zip/坐标生成并独立核对本例1-up载框名义CAM，需已有shapely；draw_panel.py另需Pillow和明确字体生成SVG/PNG/毫米DXF。不是EDA自动拼板命令，不支持任意旋转/镜像/多联板。完整历史原制造包另在仓库/案例交付包中，便携Skill不含该大工程；读取runtime/docs/verification/2026-12-06-jlc-panel.md了解实际范围与未批准项。输入必须匹配原例哈希；其他产品须按其机械、电气和工厂条件重新设计。

按runtime/docs/pcb-delivery.md继续要求的PCB/制造深度。runtime/examples/behavior/mixed-controller包含只锁定排针后实际推荐N8R8、总/子契约、适配固件和PCB JS/验收参考；它是宿主自拟基准，非已购实物或独立盲测。verify.py需完整案例证据；pcb/verify_gerber.py需shapely及实际Gerber/焊盘回读，独立构造铜连通图、检查孔注册与网间隔离，不只看passed标志。

本例真实PCB 13器件/10网、58过孔/12排针孔、两层DRC完整通过、格式0错误/0警告/1跨文档info，保存重开与制造导出/独立几何检查已执行。参考源码12文件保持不变；新固件8MiB/QIO运行配置、80MHz Octal PSRAM已构建，ROM头DIO与运行QIO须分别记录。

样例含import/layout/route-start/route-status/silkscreen/designators/readback/export.js；参数按当前工程和官方API核实，不能对已有板重复create。没有通用PCB generate子命令。4.1.126已知稀疏配置修复工具随包在runtime/tools/cli-probe/normalize-pcb-config.py，只处理关闭副本，使用显式版本与preference来源，保留前后字节与审计。制造原始包的via-only钻孔是合并PTH文件子集，交付fabrication.zip仅保留合并文件，BOM/坐标原UTF-16另提供UTF-8。physical-test.md是待执行表，所有实板项not_run。


## 项目工作流与网页

读取`runtime/docs/hardware-delivery.md`和`runtime/docs/workflow-web.md`。`workflow prepare <宿主清单> --output <新目录>`；`workflow check <项目目录>`核对；`workflow record <项目目录> --observation <实际结果>`导入证据；`workflow serve <项目目录> --port 8765`运行可选本地界面。种子`runtime/examples/workflow-project/ready`先复制到用户项目，保留历史。页面没有EDA/命令执行器，保存的是待宿主实施的修改请求。接口只在回环地址，项目修改不发布到云端；不覆盖本机旧Skill安装。

0.13：changes v0.2 保护锁定连接器的外部针序；特定引脚约束写入有来源的 endpoint_locks。实际重测后，按 runtime/docs/workflow-web.md 使用 workflow import-simulation <工作流> --session <记录> --actor agent 或 user --base-revision <当前版本号>。源图、网表、PCB、固件、场景和反馈按各自范围核对，不以样例 8/8 代替任何新版本的通过。

0.14：查看 runtime/docs/changes.md 与 runtime/docs/verification/2026-12-13-native-revision.md。运行 `revise <候选> --baseline <前版> --project <前版.eprj3> --cli <嘉立创程序> --output <新目录> [--pcb]`，仅 N8R8 指定布局。便携包中可运行 `python -X utf8 runtime/examples/behavior/native-revision/verify.py` 离线核对原生文件、改版与配套镜像；--full 仅完整仓库。

## 0.15 成品板与嘉立创扩展板

从 `runtime/examples/behavior/devkit-temperature/README.md` 读取适用条件和完整命令，以下入口通过 `scripts/run_tool.py` 调用。各步使用新输出目录，原生工程需完整复制。

1. 只有与已核对的成品板版本、线束和 LM75B 方案一致时，使用 `plan`、`generate`，然后 `expansion-board SPEC --generated DIR --cli EXE --output NEW`。板级操作需 Shapely、Pillow 和指定嘉立创 EDA 专业版。更新地址时使用同一 revise 接口，0x48 → 0x49 之外另作适配。
2. 仅需源码时用 `expansion-firmware SPEC --hardware DIR --output NEW`；构建则用 `expansion-build SPEC --hardware DIR --pio-python EXE --pio-core DIR --output NEW`。仅硬件或行为不匹配不发示例固件。
3. `expansion-simulation SPEC --hardware DIR --source DIR --build DIR --output NEW` 绑定当版硬件、生成源码、build-proof 和六个场景。只在得到实际证据后调用 observe。独立复核可运行 `python -X utf8 runtime/examples/behavior/devkit-temperature/verify.py --full`，需要 Shapely 和 Node，无需安装 EDA 或运行 Wokwi。

完整工程、采购件、固件、用户反馈、工艺与实板分别交付和记账。见 runtime/docs/verification/2026-12-13-devkit-temperature.md。

## 0.16 嘉立创目标板局部电路

先读 runtime/docs/pcb-testing.md 和 runtime/examples/behavior/pcb-electrical/README.md。用 `circuit run MANIFEST --design SPEC --ngspice EXE --output NEW` 执行。提供外部 ngspice 控制台（已试 47），不向工程目录或系统安装程序。1 表示求解完成但需复核，2 表示输入或求解异常。用 `circuit verify MANIFEST --design SPEC --study DIR` 核对同版；退出 0 仅说明数值复算一致。两者需要 Shapely。无求解器时可复查相同工程的存档，或明确标记未运行，不能将旧数据归给新板。

## 0.17 版本与局部电路

先读取 runtime/docs/workflow-web.md。用 `workflow check PROJECT` 确认当前版本。由宿主执行 `workflow import-circuit PROJECT --manifest MANIFEST --design SPEC --study DIR --base-revision N` 核对和导入；实际新求解用 `workflow run-circuit PROJECT --manifest MANIFEST --design SPEC --ngspice EXE --output NEW --base-revision N`，退出 1 说明已存档仍有工程待办。用 `workflow check-circuit PROJECT [--revision N]` 从存档重算，不能把退出 0 当用户验收或整板通过。

在独立新目录以 `python -X utf8 runtime/examples/behavior/pcb-electrical/workflow.py kit --output NEW` 重建 13 版温度案例，en 为四路底板，配合 `workflow serve NEW` 查看。主交付请保留完整嘉立创 EDA 原生可编辑工程、原生 BOM、立创准确 C 编号、坐标、制造文件和审核状态。

## 0.18 板面位置与验收单

先读 runtime/examples/behavior/pcb-bench/README.md。宿主用 `bench prepare MANIFEST --design SPEC --ipc IPC [--image MERGED --elf ELF] --output NEW`，再用 `bench verify NEW` 从输入复算。限指定嘉立创 PCB 导出和已核实行为；有运行镜像时核对实际编译表与版本，仅硬件无适用镜像时不附加程序验收。

`workflow import-bench PROJECT --plan NEW --base-revision N` 成功后用 `workflow check-bench PROJECT [--revision N]` 核对所选版。查看 review_ipc 和实板状态，不能用 plan_verified 代替实测。独立图、坐标、清单和复核输入一起交付，完整嘉立创 EDA 原生工程另存。

## 0.19 测点电压与复验

先看 runtime/examples/behavior/pcb-scope/README.md。按当版计划执行 `scope capture CSV --plan PLAN --source scope ...`，真实板号、探头、接线、采集时间、运行镜像与工况由宿主核实。合成数据用 fixture，已有仿真用 `scope replay --plan PLAN --study STUDY --case CASE --output NEW`，不能改成仪器来源。

用 `scope verify NEW --plan PLAN` 复算。查 screening / flags / issues；退出 0 不表示合格。按需 `workflow import-scope FLOW --capture NEW --base-revision N`，再 `workflow check-scope FLOW [--revision N]`。保留原始导出与接线记录，实板另交独立测试报告。

装配：`assembly inspect MANIFEST --design DESIGN --ipc IPC --bom BOM --cpl CPL --review REVIEW --output FOLDER`；用 `assembly verify FOLDER` 重放，`workflow import-assembly FLOW --inspection FOLDER --base-revision N` 导入。仅适用已核对的四路底板与温度扩展板提案。

0.21 本地画布：用已有 workflow serve 入口。首页切换“工作流 / 硬件架构”，/records 打开阶段记录与参数。点网络查同版端点；成品采购板与自设计扩展板分开。便签和虚线只存布局，不能据此改网表或验收。用户确认修改请求后读取该版 event 和 affected，按实际授权实施，重新核对嘉立创 EDA 原生可编辑工程和相关固件、验证与制造资料，再导入新证据。

0.22 节点对话：接续用户指定的本地画布时，运行 workflow inbox FLOW，结合 pending、messages 与对应版本工程证据处理待答问题。用 workflow reply FLOW --revision N --topic TOPIC --after LAST --reply-to ID --text "答复" 回填；LAST 是该话题最新编号，ID 是该话题尚未回复的用户消息。遇到冲突先重读。历史用 workflow inbox FLOW --revision N 只读查看。讨论与变更分开，回复不改变验收或授权；用户确认的请求另读 event 和 affected。方案节点取消参考再勾选后修改许可为 unspecified，按只读处理。
