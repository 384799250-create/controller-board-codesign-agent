# 主控板协同设计 Agent｜项目复评

复评基线：2026-12-12（北京时间），[08254f4](https://github.com/384799250-create/controller-board-codesign-agent/tree/08254f4dddc53c4f86c24e92f7321a821b174085)。12 月 13 日整理完成。源便携包 0.12，本机安装 0.7。本次是验证阶段，保留原始失败与限制，没有改变运行逻辑或引入第三方框架。

## 结论与取舍

**保留现有嘉立创执行链，先修改版一致性，再扩第二种硬件。** 现在能展示宿主从需求选模组、实际创建嘉立创 EDA 工程、导出和回读，并能在一块两层板上从原生 PCB 检查到制造铜层。这是最有价值的成果。最大风险是修改一个约束后，另一个工具仍拿旧接线或旧验收结果报成功。更强的模型能提出新测试、查资料和编排工具，不能替代这些确定性检查。

适合当前演示的主张是“从已有硬件和目标出发，生成、核对并追踪一类 ESP32 控制板的嘉立创原生工程与按需固件”。不能承诺任意产品、任意主控或任意原工程都能自动改版并投产。保留长期目标：用户不写 JSON，宿主处理已有硬件、只有产品目标或混合输入，决定整机方案与采购/定制边界；自设计部分提供嘉立创 EDA 原生可编辑工程，继续原生 BOM、立创准确 C 编号、PCB、坐标、制造文件、嘉立创工程审核、用户和实板验证。固件生成、是否参考源码、是否允许修改分别决定。网页可选，不依赖子 Agent 或独立模型服务。ESP32 为首阶段，STM32 等按资料与实证扩展。机器猫只作为未来验证对象。

| 能力 | 已有实证 | 仍不能证明的事 |
| --- | --- | --- |
| 需求、方案与选型 | 三种输入和固件选项有受限样例；目录比较经典 ESP32、C3、S3 共 34 个准确模组 | 完整整机推理、未知硬件澄清、任意板卡选型或跨平台生成。开发板名称送入模组选型器返回 no_match |
| 采购与定制 | 能记录成品板直接集成或配扩展板、模组配底板、裸芯片配主板 | 只有模组底板达到下述 PCB 深度。成品板还需准确版本、连接、供电与装配依据 |
| 嘉立创 EDA | 9 个 PCB 天线 S3-WROOM-1 型号可尝试共用规则；N8R8、N16R8、N8R2 有真实原理图记录 | 主要为外供电、固定排针、GPIO4～7 的 1～4 路逻辑输出。更换模组或路数仍属同类电路 |
| 固件 | 已有 ESP-IDF 目标构建、主机逻辑测试、只读参考与许可后改副本等记录 | 编译不证明实板启动；案例同步器对 UART 有漏检，尚无通用驱动适配 |
| PCB 与制造 | mixed-controller 一种控制板有原生 PCB、Gerber、钻孔、原生 BOM、CPL、历史在线物料匹配和独立铜连接检查 | 板框、孔数、器件和无源值多处按此板约定。厂审、当前库存、贴装方向、实板均不能由旧记录推出 |
| 仿真与网页 | PCB 派生 UART/GPIO 数字测试台及自定义仪器；横向流程画布有历史和影响预览 | 网页保存请求后需宿主执行。Wokwi 不模拟目标 PCB 的全部物理行为，未取得用户反馈 |
| 复现与工程维护 | 真实开发历史、便携包、自动化测试、异常输入与失败记录可查 | 基线缺根级许可声明、统一依赖清单及自动 CI；需先确认作品许可、分清外部代码和资料的授权范围 |

## 新实测：不预选准确型号的两路设计

[需求与原始证据](../../artifacts/behavior/2026-12-12-reassessment/n8r2)由本轮宿主自拟，结构化输入从已有混合样例派生，非客户订单、独立盲测或第二类产品。外供稳压 3.2～3.4 V、至少 600 mA；双核、Wi-Fi、PCB 天线、至少 8 MiB Flash 和 2 MiB PSRAM，优先减小存储冗余。输出接高阻测量端，每路独立 10 kΩ 下拉。锁定 J2 为 C492403。本例只交原理图。

选型输入未指定模组，推荐 **ESP32-S3-WROOM-1-N8R2 / C2913204**，8 MiB Flash、2 MiB Quad PSRAM，备选 N16R2、N8R8。参照乐鑫 [模组手册](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf) v1.8 第 3、11 页；归档摘录在 `artifacts/behavior/2026-12-06-mixed-controller/sources/module-page-{03,11}.txt`。

| 约束 | 真实导出及重开结果 |
| --- | --- |
| A / GPIO7 | TEST_A = U1.7、J2.2、R3.1；R3.2 接地 |
| B / GPIO5 | TEST_B = U1.5、J2.4、R4.1；R4.2 接地 |
| 空脚 | J2.1、J2.3 未连接 |
| 物料与连接 | 11 器件、6 组 BOM、8 网络；逐位号 MPN、C 编号和端点一致 |
| 真实 CLI | 嘉立创 EDA 专业版 4.1.126.e878aa07、HALF_OFFLINE；47 次调用，冷缓存在线查库，严格原理图 DRC 无违规，保存、关闭、重开与会话清理通过 |
| 文件格式 | 0 error、1 warning（COMPANION_MISSING，默认 CANVAS）、1 info（REF_UNVERIFIABLE，跨文件引用） |

**图面缺陷仍保留**：[导出图](../../artifacts/behavior/2026-12-12-reassessment/n8r2/exports/schematic.png) 和实际 P1.esch2 写有 `J2: digital outputs (1..4)`，源自 `codesign_agent/eda/generate.js:79` 的固定文本。按上表接线，不能把 1、3 脚当输出。打开时保留完整工程目录，使用其中的 .eprj3，选择 **Schematic1 → P1**；Schematic1_1 和 PCB1 为模板。本例未生成 PCB 或固件，不能借用另一块 N8R8 板的 BIN 或制造记录。

`n8r2/run.json` 是去除本机路径的运行摘要，保留原始命令和响应哈希，不是完整原始日志；`046-verify-reopened.json` 是实际重开响应。SHA256 清单覆盖 20 份文件，证明与归档的字节一致，不能独立证明所有外部动作。原理图 SHA256 为 `78e3619b386a9de9af7904825b8829700bcc1900a917064082e7bac8d7fc7a4f`。

## 哪些检查会漏掉错误

以下反例在内存、临时目录或流程种子副本运行。没有给实际工程写入错误引脚，也没有为真实项目制造用户、工厂或实板记录。相应文件在[复评证据目录](../../artifacts/behavior/2026-12-12-reassessment)。

| 优先级与问题 | 可复现观测 | 下一阶段通过标准 |
| --- | --- | --- |
| P0 · UART 的引脚与物理端点分开校验 | 临时将 uart_tx_gpio 从 43 改为 17。规划仍为 U1.37→J3.3，真实 U1.37 是 TXD0，U1.10/IO17 空接。同步器写出 GPIO17，带真实网表和 SDK 校验仍退出 0。见 uart.json、scope.json | TX/RX 从同一接口表解析到封装脚、网络、外部端子、固件常量。当前固定接线不支持的变更在写入前明确拒绝；原 43/44 通过 |
| P0 · 排针型号锁定，通道顺序未锁定 | inventory 明确固定 J2.1～4。仅交换 contact_1/2 的物理脚名，通用检查 baseline_locks=passed、binding_changes 为空，plan --baseline 仍 plan_ready，OUT_1 变成 J2.2。见 change-report.json、results.json | 允许声明独立的器件、端点、信号、方向和连接锁。外部换序必须被拦截；内部 GPIO 合法重映射且外部顺序不变时可通过，列出重验项 |
| P0 · PCB 失效没有传到依赖此板的验收 | 在真实种子副本撤回 PCB，自测仍 completed、用户仍 awaiting_user；合成已完成流程里用户仍 completed。机械变更预览也未列出两者。见 results.json、scope.json | 记录测试对象及所用原生板、网表、CAM、BIN、模型、场景指纹。目标板变化后相关结果待复验，纯接口结果保留原适用范围。旧反馈只存历史 |
| P1 · 完成后修改固件无法保存 | 合成流程中固件变更使用户验收过期，制造仍 completed，保存报 Completed stage has unresolved upstream dependencies，版本仍为 1 | 修改须生成新版本。用同一组依赖计算预览、保存、导入和失效；区分可保留的厂方文件审查与整机放行。只采购成品板时 physical 也要有适用前置条件 |
| P1 · 工作流与设计规格不一致 | 有参考源码时，规格允许 unspecified 并按只读处理；工作流拒绝它却接受 not_applicable。直接集成可用空采购表，缺板卡版本字段。手工更改流程固件选项后，原 design 证据仍过通用校验 | 统一选项语义并检查导入的规格版本与摘要；未确认不得写参考源码。采购板缺型号、版本、来源或连接依据时不能标记设计已完成 |
| P1 · 部分场景可被删去，物理缺口没有独立交接 | 候选只保留 vectors，删除 target_pcb、manual、timeout 后 inspect 仍接受；另一方面有任何 uncovered 就无法完成当前仿真门禁 | 按需求确定必测场景并核对完整性。数字行为、模拟电路、实板分别指派验证方法与证据。缺测继续阻断相应范围，不把 C1～C3 瞬态改标为已覆盖 |
| P1 · 图文与连接不一致 | N8R2 真实案例的四路注释与两路网表冲突，DRC 不会发现 | 从同一接口表生成注释与接线说明；覆盖单路、非连续双路、四路，检查真实导出与重开 |

**如何解释反例：** 现有 N8R8 原板 UART 配置为 43/44，本轮没有发现它接错。错误发生在变更后的单个检查环节。样例专用 `verify.py` 另查 J2 顺序，仿真另查 GPIO 映射，不能由此推出整条制造链必然放行。工作流记录器也不是权限审批或工程语义验证器。

关键实现位置（基线）：`codesign_agent/planner.py:121` 与 `examples/behavior/mixed-controller/firmware/sync_contract.py:30,64` 分别固定网络和生成常量；`codesign_agent/changes.py:49` 的组件锁只保留身份；`codesign_agent/workflow.py` 的 STAGES、AREAS、record 分别维护依赖和影响；`codesign_agent/simulation.py:269,333` 检查提供的场景和覆盖缺口。

适用性探测还发现：40×40 mm 可作为有来源的尺寸要求通过规格层，规划明确返回 UNSUPPORTED_CONSTRAINT；inout 被规格拒绝。两者是当前边界，不能删掉需求换取生成成功。双向总线还需开漏、上拉、电压、地址和占用等实际语义，仅增加一个枚举不足以支持 I²C。

## 复核已有 N8R8 主控板

- **原生 PCB 与 CAM**：目标文件 PCB2.epcb2，50.8×45.72 mm，两层，13 器件、79 焊盘、189 线段、58 过孔。重算 10 个网络、50 个有网接触点、70 个镀通孔的导通、隔离与孔注册通过。此次沿用原板 DRC 证据，没有重新执行 PCB DRC。见 pcb-test-report.json。
- **两个回读版本**：历史 reopened-readback 有 185 段，可用于其原始 DRC、规则和焊盘复核。与最终板逐段对比会被拒绝；应使用 final-readback 的 189 段。器件、过孔和铺铜一致，分组中心线最大观测偏差约 0.071 mil；不能由段数差异断言电气错误。两份历史数据均保留。
- **固件与配套仿真**：本轮重新执行样例核查、实际网表/SDK 同步检查、主机 C 逻辑编译与测试、Node 对本地 WASM 的独立测试。未重新构建 ESP-IDF 目标镜像或运行 Wokwi 云端。[12 月 7 日目标板派生测试台](2026-12-07-target-pcb.md)已有 8/8、手动四路和超时清零的实际网页记录；更早的开发板演示不计入。C1～C3 瞬态、电源爬升、带载、RF、发热、焊接等仍需模型或测量。理想 RC 计算不能代表这些行为。
- **验收与制造**：simulation-report.json 为 Agent passed、用户 pending、定稿 false。production-report.json 核对 15 个文件、13 件 BOM 与 13 个坐标，仅接受 local_verification，仍有 9 项阻断（四类审核、D01～D04、候选阶段）。主要涉及成品孔、热孔与钢网、载框和天线窗口、贴装方向与生产稿。workflow revision 1：用户 awaiting_user，制造和交付 blocked，实板 pending。未冻结生产包。
- **运行环境**：Windows、Python 3.12.10、Node 24.20.0、Shapely 2.1.2。基线 245 项 Python、13 项 Node 和 Skill 结构检查通过；Shapely 有 resolution 弃用提示。0.12 便携包 401 项清单与源码逐字节核对，安装版 0.7 的 227 项另核。原 0.12 ZIP SHA256 `9dbf10e3874375b46e58fc7e7eedb0a431ae859595cb475d34b81537627d8014`。本次没有重发或覆盖该版本。

## 参赛准备与复用顺序

[官方活动页](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)于 2026-12-12 核对，报名立项及提交窗口为 2026-12-03 至 2027-02-12，以最新规则为准。AI Agent 赛道可用宿主 + Skill/Workflow。作品应展示实质工程接入和真实执行，围绕可验收目标保留持续开发记录。官方提到核心目标与加权完成度 80% 的核验，详细权重未确定，不能从测试数量估算项目百分比或获奖概率。

| 对照项 | 已有 | 提交前补齐 |
| --- | --- | --- |
| 公开仓库与中文材料 | GitHub、中文 README、目标验收表、连续真实历史、完整话题 `#嘉立创EDA AI生态热身赛` | 核对立项、授权和作品提交状态，制作可访问的真实操作视频，视频包含完整话题 |
| 至少 3 个可运行测试案例 | README 给出新双路设计复核、真实 PCB/CAM 重算、异常输入阻断及实际结果 readme-cases.json | 这些是离线复核，不是 3 个独立整机。另展示宿主从自然语言到真实 EDA、一次原工程改版和一次明确拒绝；以实际赛事审核为准 |
| 模型与复现 | 此次可识别 Codex 桌面 / OpenAI GPT-6，记录基线、输入、命令、预期、真实工程和响应摘要 | 未暴露更细快照；正式演示记录可核验的模型版本、同一作品版本与完整步骤。至少一家厂商，多厂商兼容须另跑相同版本和样例；换模型不算多厂商证据 |
| 原创性与工程深度 | 嘉立创真实 CLI、器件核对、软硬件同步、原生 PCB 与 CAM 独立检查 | 用真实工程演示保留用户锁定件和人工编辑的增量变更。另存新工程、替换界面或回放预设结果不能替代这项能力 |

本轮只评估复用路径，没有下载或并入新库。以下为技术建议，实际纳入代码前按固定提交逐文件检查许可、署名与分发范围。

1. **先做接口和改版验证。** 查 [嘉立创 CLI](https://github.com/easyeda/easyeda-cli-skill)、[格式](https://github.com/easyeda/easyeda-format-skill) 与 [API](https://github.com/easyeda/easyeda-api-skill) 的官方示例，研究原工程内的最小修改与回读。参考 [atopile](https://github.com/atopile/atopile) 的接口、单位和复用电路约束。继续输出嘉立创原生工程，不为迁移框架改交付格式。
2. **再做不同类型的产品。** 参考 [esp-dev-kits](https://github.com/espressif/esp-dev-kits) 和[乐鑫硬件修订说明](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html#hardware-revision-details)，首选验证版本明确的成品开发板 + 一块嘉立创 I²C 扩展板。DevKitC-1 初版与 v1.1 的板载 RGB 分别使用 GPIO48、38，部分 Octal 存储配置占用 GPIO35～37。必须同时核对板卡修订和模组配置；不要把开发板 SKU 的状态移植到独立模组。
3. **按证据缺口扩展测试。** 具备真实元件参数和边界条件后，再考虑 [ngspice](https://github.com/ngspice/ngspice) 做局部电源/复位分析；[Wokwi CLI](https://github.com/wokwi/wokwi-cli) 只处理配套数字测试，运行服务条件另计。实际器件没有模型时，可用经独立协议测试的项目内数字模型，记录原生、自定义、行为替代和未覆盖，不为模拟器更换锁定器件。
4. **后置界面换库。** [elkjs](https://github.com/kieler/elkjs) 可用于依赖图自动布局，[xyflow](https://github.com/xyflow/xyflow) 可对照编辑交互。先让阶段和依赖来自同一份规则，再决定是否替换现有横向画布。[tscircuit](https://github.com/tscircuit/tscircuit) 可参考多视图组织，[easyeda-agent](https://github.com/zhoushoujianwork/easyeda-agent) 用于同类能力对照，许可未厘清前不直接搬运实现。

**下个里程碑的演示脚本**：用已有原生工程的工作副本，保留人工标注和锁定排针；先尝试错误换序和 UART 错配，必须在交付前拦住；再合法交换内部 GPIO，保留外部通道顺序，展示最小工程差异、新接口表和新构建；重新检查 DRC、网表与关联 PCB，旧验收不得沿用。整板未改时也应能保存固件改版并只重验受影响项。此关通过后，再走成品板 + I²C 扩展板，要求有版本证据、双向总线约束、嘉立创原生扩展板、固件正负向测试及实际改版。上述均为待开发验收标准。

## 如何复核

在**完整仓库**根运行；历史便携包不含本次脚本和全部归档。先看 [README 三个案例](../../README.md#三个可运行案例)。若要检查漏检和现有状态，使用以下命令，带输出目录的每次换新路径：

```powershell
python -X utf8 tools/recheck-20261212.py --probe
python -X utf8 -m codesign_agent workflow check examples/workflow-project/ready
python -X utf8 -m codesign_agent simulation check examples/behavior/mixed-controller/pcb-test/ready/session.json --output work/review-sim-01
python -X utf8 -m codesign_agent production check artifacts/behavior/2026-12-06-production-review/review-request/review-current.json --output work/review-prod-02
```

前两条预期退出 0。第一条在临时副本重放反例，只打印观测；退出 0 表示复核程序完成，不表示基线缺陷应当保留。后两条预期退出 1，分别表示尚未完成用户/覆盖验收和制造审核，详见报告。基线测试命令为 `python -m unittest discover -s tests` 和 `node --test tests/test_eda_library.cjs tests/test_runtime_match.cjs`。

<a id="regenerate"></a>

### 重新生成双路嘉立创原理图

仅在已配置嘉立创 EDA 专业版 4.1.126.e878aa07、可用 CLI 与系统器件库时执行。以下为复现路径示例，按本机修改 CLI 路径。最后一步会新建本地工程；如已有同名工程，保留原件，先使用独立的工程工作环境。重新生成的工程 ID、字节和查询结果可能不同，应比对约束、器件、网表、DRC 与重开。

```powershell
$reviewInput = 'artifacts/behavior/2026-12-12-reassessment/n8r2'
python -X utf8 -m codesign_agent select "$reviewInput/selection.json" --output work/review-select-01
python -X utf8 -m codesign_agent plan "$reviewInput/hardware.json" --selection "$reviewInput/selection.json" --output work/review-plan-01
python -X utf8 -m codesign_agent generate "$reviewInput/hardware.json" --selection "$reviewInput/selection.json" --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --cache-dir work/review-cache-01 --output work/review-eda-01
```

预期依次为 recommended / N8R2、plan_ready / 11 器件、schematic_verified / 重开 8 网。此命令从宿主整理好的输入开始，不代表自然语言理解的独立盲测。没有重跑云端仿真、公开 Wokwi 工程、下单、烧录、联系供应商或生成用户反馈。
