# 可选本地网页工程流程

底层仍为Skill + 工作流 + 工具。网页用于查看、修改请求与记录同步，不需要独立模型服务；不自动执行EDA、编译、Wokwi、采购或烧录。用户直接点击/填写修改说明，宿主承担工程操作及证据整理。

## 启动与使用

```text
python <skill>/scripts/run_tool.py workflow check <工作流目录>
python <skill>/scripts/run_tool.py workflow serve <工作流目录> --port 8765
```

打开输出的`http://127.0.0.1:8765`。服务只绑定本机回环，不对局域网开放，不是云端发布。关闭终端或Ctrl+C停止。网页需此本地服务，不能双击HTML代替；保留原CLI无界面使用方式。本机安装版仍0.7，使用0.22便携包时传其明确路径。

真实案例只读种子位于`runtime/examples/workflow-project/ready`；先整体复制到自己的项目目录再运行，避免更改样例。其状态来自实际mixed-controller记录，未重新执行EDA/构建：用户pending、工厂D01～D04 open、实板未做、完整整板物理仿真未实现。历史日期为本地初始化时间，原工程日期/范围见证据。

点击阶段可见说明、阻塞项与哈希绑定产物；流程显示硬件盘点→需求→方案，电路/程序并行，Agent自测、用户验收、PCB、制造、实板和交付。PCB设计可先推进，定稿/制造不能以它代替用户验收。

## 协同设计无限画布

首页是同一工程的两个视图。工作流按真实依赖从左到右排列，点击节点查看证据，点“阶段记录与参数”进入原有记录页。顶部“工程记录”可调整方案与独立固件约定，窄屏从问号菜单进入。可用 `/?stage=pcb` 直接打开 PCB 或 `/?mode=hardware` 直达硬件，附加 `&revision=17` 查看有该版本的工程。

- 工作流：按住空格或鼠标中键拖动，滚轮缩放，按 1 看全图。V 选择，H 平移。Shift 加选或从空白处框选，选中两项后点左侧分组。组标题可拖，右侧按钮可折叠。选择便签或组可编辑或移除。横向整理会重排节点；Ctrl+Z 撤销布局，Ctrl+Shift+Z 重做。手机默认平移，双指缩放。
- 硬件架构：实线按嘉立创 PCB 检查记录里的同网端点绘制，不表示信号方向、铜线路径或通断实测。点网络名或选择网络筛选，再点同名网络取消。搜索支持位号、网络和料号。温度板试选 SDA，对照采购板 J1.12 / GPIO8、扩展板 J1.2、U1.1 和 R1.2。未提供有效 PCB 时只列采购资料。
- 从卡片右侧大圆点拖到另一张卡片的左侧大圆点建立虚线提议；点击虚线删除。便签、虚线、位置和视角按版本和视图存入工程目录的 `canvas-*.json`，不会更新工程版本。看到“布局已保存”再关页。出现版本冲突时先保留自己的文字，重新加载最新记录。历史可临时展开组查看。新版本独立排版，旧布局仍在对应版本中。
## 在节点中设计和讨论（0.22）

- 点击阶段或器件，在原位看图纸、状态、位号、网络和资料。多个节点可同时打开，屏幕能容纳时一起居中。双击展开的标题或点四角按钮专注查看；图钉固定，点空白收起其余节点。Esc 先退出专注，再收起未固定节点。最后一个节点收起时恢复视角。
- 节点输入框对应本版该节点，底部输入框讨论整个项目。回车或箭头发送，Shift+回车换行。点讨论标题查看消息；“引用”把消息放回输入框。文字草稿仅存在本浏览器、同来源（含端口）、同工程路径、版本和话题下。历史版只能查看。发送讨论不会改版或触发工程操作。
- 在节点里输入要求，点“修改”，核对关联对象及实际影响范围，再点“预览影响”。同时选中多个器件或阶段，可用底部“联合修改”；底部的发送箭头仍只发全局讨论。点击“确认保存修改请求”才创建新版本，受影响阶段待复验，宿主继续操作并回填证据。
- 在“方案选择”直接修改生成固件、参考源码、修改参考源码许可及是否已有可运行固件。取消参考会将修改许可置为不适用；重新勾选时恢复未约定（只读）。点“核对固件变更”查看前后差异，再预览影响和确认。

### 宿主如何回答

网页不会自行启动模型。宿主在同一工作流目录读取待答消息，核对该版本的工程依据后回填。示例仅适用于 v17 的 PCB 话题最新一条就是问题 #1 的情形：

```text
python -m codesign_agent workflow inbox FLOW
python -m codesign_agent workflow reply FLOW --revision 17 --topic flow:pcb --after 1 --reply-to 1 --text "根据本版工程核对后的答复"
```

FLOW 替换为工作流目录。用 inbox 的 pending 找问题，按原消息的 topic 回复；--after 是同话题最新消息编号，--reply-to 是要回答的问题编号。不同话题共用本版递增编号。冲突时重读，切勿盲重发。可用 inbox FLOW --revision 17 回看旧版。前台页面约每 4.5 秒检查新消息。用便携包时把命令前缀换为 `python <skill>/scripts/run_tool.py`。

## 工程记录页 /records

原 0.12 横向工作流仍在记录页：主线从左到右，不再向下折返。默认100%保证节点可读；拖动画布空白处或横向滚动查看后续，画布聚焦后方向键左右平移，Home/End到开头/末尾。“适应画布”查看整体依赖，“画布缩放”可回100%，“定位所选”回到当前节点。选择阶段后打开可收起的右侧详情面板，Esc可收起；手机同样保留横向画布，也可用“跳转阶段”直接查看。平移/缩放/展开详情不保存工程版本或改变验收状态。

“方案选择”可调整[硬件组合](hardware-delivery.md)、是否自设计PCB及三个独立固件选项。另有runnable表示当前是否已有可运行固件：**不生成新固件也可拿已有固件进行用户仿真**；没有可运行固件则交互仿真明确不适用，不强制生成。硬件-only仍可参考代码，修改许可独立保存。

## 变更与复验

任何阶段可提出新要求，选择影响领域并预览：

- 引脚/接口：电路、固件、数字测试、用户、PCB、制造及实板。
- 尺寸/外壳：PCB、制造、实板及最终交付；测试对象为目标板时还包括自测与用户验收，保留无关的固件证据。
- 固件行为：程序、自测、用户、适用的制造放行、实板及交付；供电/器件或产品方案按相应更广范围复核。
- 仅说明文字：保存说明版本，不自动使技术证据失效；宿主须确认真实属于文字修改，工具不做自然语言工程语义判断。

这是明确领域驱动的保守影响分析，不是自动读任意自然语言/C代码推导全部依赖。保存新revision，将受影响阶段标stale，保留旧产物和前版。网页显示“等待宿主实施”，没有自动修改eprj3/PCB/固件或伪造复验。新增结果按依赖使后续旧完成记录失效，未解决的阻塞继续保留。

版本通过HEAD和递增独立JSON文件存储，网页历史只读；旧页面提交会发生版本冲突而不覆盖新修改。证据按哈希保存，读取时核对；这些不能认证用户身份、外部文件或工程真实性。网页没有“全部标为完成”按钮。

## 宿主记录实际结果

宿主先完成实际设计/编译/测量并归档源文件，再整理记录导入：

```text
python <skill>/scripts/run_tool.py workflow record <工作流目录> --observation <宿主实际结果记录.json>
```

记录含base_revision、stage、status、note、blockers、evidence（path/sha256/kind/description）。工具复制准确字节，不执行记录所描述的动作。stage完成须有证据、无未解决blockers、上游有效；用户/工厂/实板分别要求user_feedback/factory_reply/physical_measurement，Agent日志不能代替。来源真实性与工程充分性仍由宿主负责，不能仅改kind冒充真实反馈。

网页每5秒同步宿主新记录，存在未保存草稿或正在查看历史时不覆盖当前内容。录入结果不等于自动推进所有阶段，交付完成需要所有适用阶段有效。

新项目由宿主准备workflow_version=0.2的manifest，project、delivery、firmware、完整stages，然后调用`workflow prepare <manifest> --output <新目录>`。不修改旧共享规格v0.1/v0.2；此格式是可选项目流程层。实际样例生成脚本为`examples/workflow-project/prepare_mixed.py`。

## 文件与本地边界

只暴露静态页面、指定版本的归档证据与两个修改接口。导入HTML/SVG/JS等不作为可执行页面返回。写请求检查Host、Origin和页面临时token，拒绝跨站写入；不提供任意命令、任意文件读写接口。支持单个本地服务的并发版本检查，不把文件哈希/回环绑定宣传为身份认证或多人云协作。复制工作流目录即可保存/恢复，不删除历史；0.10及之前交付原样保留。

## 0.13 目标板证据导入

可从 `python examples/workflow-project/prepare_mixed.py --output work/mixed-flow-01` 准备独立 v0.2 项目。已有 v0.1 历史快照只在其原始范围内有效。新快照通过 session 复算仿真报告；新生成的固件镜像以 firmware_image 放在 firmware 阶段，直接使用现有镜像则在 solution 提供。对于目标板，准备一份当前 pcb-test 报告，及与仿真一致的设计规格。清单、观测与版本由宿主整理。

有真实新反馈时，先按 simulation observe 形成新 session 快照，再执行：

```text
python -m codesign_agent workflow import-simulation <工作流目录> --session <新session.json> --actor user --base-revision <当前版本号>
```

导入新自测用 agent，用户反馈用 user。没有对应记录会拒绝；负向反馈保留为 blocked。变更后重测不能只重贴旧日志。定制板默认 target_pcb；interface_only 可以在候选板完成前测试固件，但不能据此放行定制板。直接采购时不适用的 PCB 和制造节点单列，实板仍须经过适用的自测和用户阶段。

## 0.14 的 12 个改版记录

完整仓库运行 `python -X utf8 examples/behavior/native-revision/workflow.py --artifacts artifacts/behavior/2026-12-13-native-revision --output work/revision-flow`，再用 workflow serve 打开该目录。脚本将已有真实工程结果按依赖导入新工作流，记录时间为导入时间。v1 为原板，v2 请求换内部引脚，v3～8 逐项核对新规格、方案、原理图、固件、PCB 和实际 Agent 观察，v9～12 为用户待验收、制造阻断、实板待测和未完成交付。

## 温度探头的改版流程（0.15）

在仓库根或便携包 runtime 执行：

```powershell
python -X utf8 examples/behavior/devkit-temperature/workflow.py --output work/kit-flow-01
python -X utf8 -m codesign_agent workflow serve work/kit-flow-01 --port 8765
```

v1 是 0x48，v2 请求换地址，v3～12 逐项导入 0x49 的设计、实测证据和待办。顶部可定位当前待办。选择历史版本只读查看旧产物；历史截图中的固件不能算当前通过。预览机械修改会使 PCB、目标板自测与用户验收、制造、实板和交付需复核，保留独立的固件构建。当前 Agent 受阻于本版 Wokwi 实跑，用户 pending，制造及交付 blocked。[实测截图和状态](verification/2026-12-13-devkit-temperature.md)。

## 0.17 在画布上核对本版电路

在仓库根或便携包 runtime 从零重建一条流程。Python 3.12 与 Shapely 2.1.2 已验证。选 `en` 复查模组底板，选 `kit` 复查成品开发板配套的温度扩展板。每次选择新目录。宿主负责准备和导入，用户直接看图或用自然语言提修改。

```powershell
python -X utf8 examples/behavior/pcb-electrical/workflow.py en --output work/en-flow-01
python -X utf8 -m codesign_agent workflow check-circuit work/en-flow-01 --revision 13
python -X utf8 -m codesign_agent workflow serve work/en-flow-01 --port 8765
```

打开本机 http://127.0.0.1:8765 ，按“跳转阶段 → 局部电路分析 → 短时断电”，可切换工况、局部放大、读光标、对照实板测点或下载离线 ZIP。每条工况链接包含版本；“返回开发流程”回到对应节点。v1～12 保持原历史，v13 增加电路分析。选 v12 会回到 PCB 阶段。实板测点是建议，不是实物读数。查看[浏览器验证记录](verification/2026-12-13-workflow-circuit.md)。

### 用现有工程与自己的新结果

工作流格式 0.3 在首次成功导入或真实运行时启用。要求当前方案是自设计 PCB、测试对象是目标板、设计与 PCB 均有匹配证据。已有 0.1 / 0.2 不自动升级；历史只有接口证据时先补充目标板的对应记录。直接集成采购板不要求自设计 PCB 分析。

```powershell
# 已有温度板 v12 时，核对并导入已有求解（与上面的 kit 快捷脚本二选一）
$p = 'examples/behavior/devkit-temperature/ready/project'
$m = "$p/hardware/pcb-test-manifest.json"
$d = "$p/design.json"
python -X utf8 -m codesign_agent workflow import-circuit work/kit-flow-01 --manifest $m --design $d --study artifacts/behavior/2026-12-13-pcb-electrical/kit --base-revision 12

# 有外部 ngspice 时，从当前 v13 真实重算，另存新目录，并复核 v14
python -X utf8 -m codesign_agent workflow run-circuit work/kit-flow-01 --manifest $m --design $d --ngspice 'D:/tools/Spice64/bin/ngspice_con.exe' --output work/kit-run-02 --base-revision 13
python -X utf8 -m codesign_agent workflow check-circuit work/kit-flow-01 --revision 14
```

- `workflow check` 核对阶段、归档成员、文件和报告摘要、工况与阻断关系。无需新开 EDA、启动求解器或重做几何检查。
- `import-circuit` 先打包，再从临时目录检查同版规格和五份 PCB 输入、重算 CAM 与波形。不能用 `record` 代替，也不能把同一分析摘要重新导入充当重算。导入成功退出 0 后仍要读 electrical 与 blockers。
- `run-circuit` 由宿主指定本地程序，先检查板版，实际求解后复核归档。即使结果相同也会产生新运行事件，标出是否与上次结果相同、程序摘要与起始时间。退出 1 表示已保存但有工况需工程复核；异常退出 2，不更新工作流版本。
- `check-circuit` 只依赖工作流目录与复核工具。复算整套证据，退出 0 表示结果一致。也可解开节点提供的 ZIP，在解压目录使用 `circuit verify inputs/board/pcb-test-manifest.json --design inputs/design.json --study study`，或直接用浏览器打开其中的 `study/index.html`。解压包仅为分析证据，嘉立创原生可编辑工程请使用完整交付目录。

### 变更如何传播

当前支持的两类分析固定使用[已核实的电路条件](pcb-testing.md)，未展开到任意电路。电路结果是制造审核的独立前置项，数字自测和用户反馈另行处理。实际引脚、供电、器件和机械变更会使目标 PCB 及其电路证据过期。纯程序行为、数字模型变化保留局部 RC 记录；若涉及总线时钟、负载、供电、上拉等，必须同时选择相关硬件或电路范围。单选“电路工况/边界条件”只影响局部分析、制造、实板和交付。预览和保存只记录请求，不解析文本生成任意求解条件。若改了条件，宿主须核实并适配新模型，原条件复跑不能代表新条件已测。

## 0.18 从测点查看原始位置与对应工况

接续上面的四路 v13 示例，先用 Ctrl+C 退出查看服务。在仓库根或便携包 runtime 执行：

```powershell
python -X utf8 examples/behavior/pcb-bench/prepare.py en --output work/en-plan-b01 --workflow work/en-flow-01 --base-revision 13
python -X utf8 -m codesign_agent workflow check-bench work/en-flow-01 --revision 14
python -X utf8 -m codesign_agent workflow serve work/en-flow-01 --port 8765
```

[定位测点节点](http://127.0.0.1:8765/?stage=bench) → 查看板面测点与验收单 → 选 J2.3，核实 U1.4 / GPIO4 与 D03。选 J1.3 → P04 可跳到短时断电的局部波形。温度板使用 `kit` 和另一组目录；选 J1.3 → K04 对照总线高脉宽。另有[完整命令](../examples/behavior/pcb-bench/README.md)和[验证记录](verification/2026-12-13-pcb-bench.md)。

- 独立准备后用 `workflow import-bench PROJECT --plan DIR --base-revision N`。首次导入启用流程格式 0.4；此前未导入电路时，局部分析保留待办，不代填结论。新计划可在制造未放行时准备。手工 record 不能直接完成计划。
- 工作流导入时完整重算并比较独立输出。流程仅保存计划、清单、CSV 和输入归档，使用工具自带模板显示。普通打开不重新运行几何求解；`check-bench` 才从归档重算 PCB/CAM。`matched` 表示与审核文件所列 IPC 字节一致，`not_listed` 表示载框清单未单列，`no_current_review` 表示无当前审核可对照。这些值不表示厂审通过。
- 实板阶段要求适用的制造和测点前置条件。替换 PCB、固件或送审 IPC 后核对新计划；仅更新模型或局部工况不使物理接线失效。只改测点/验收方法影响计划、实板与交付。历史可查但不可用旧版批准新版。待测步骤不接受勾选代签，应用实际记录并复核。

## 0.19 按测点查看波形记录

接续上面的四路 v14 示例，先退出服务，再在仓库根或便携包 runtime 执行：

```powershell
python -X utf8 examples/behavior/pcb-scope/replay.py en --output work/en-traces-s01 --workflow work/en-flow-01 --base-revision 14
python -X utf8 -m codesign_agent workflow check-scope work/en-flow-01 --revision 15
python -X utf8 -m codesign_agent workflow serve work/en-flow-01 --port 8765
```

[定位测点节点](http://127.0.0.1:8765/?stage=bench) → 查看波形与测点读数 → P04 → 慢爬升。选择“稳定瞬间 EN”查看 50 ms 时约 2.714 V；点 EN J1.3 返回板图。温度板选择 K04 的“线电容增加 20%”，点击 SCL 最短高电平，左右键可查原始样本。桌面和手机均可筛选步骤、来源与结果，下载单份 CSV、分析报告及完整 ZIP。独立测点 HTML 和电路报告按原版保留，无工作流读数入口。

首次成功导入启用流程格式 0.5。用 [scope capture 与 import-scope](../examples/behavior/pcb-scope/README.md) 追加实际导出，假设和仪器信息由宿主核实。修改板、计划或适用镜像使旧记录只留历史；只更新电路工况会使旧仿真过期，保留仍适用的仪器声明。新仪器声明会让已完成的实板和交付结论待复核。回放不修改阶段状态。无对应波形的版本不会显示入口。

快速复现 v15 与交付包的 v16 都是回放记录。交付包 v14 多一次真实求解，v15 为计划。打开交付包请用实际版本，不再重复导入。详见[验证记录](verification/2026-12-13-pcb-scope.md)。

## 装配复核

`python -m codesign_agent workflow import-assembly FLOW --inspection FOLDER --base-revision N` 升级到工作流 0.6。打开装配节点可选位号、物理焊盘、送审坐标和顶铜增减，下载复核单或原始输入。`workflow check-assembly FLOW --revision N` 可重放已有记录。
