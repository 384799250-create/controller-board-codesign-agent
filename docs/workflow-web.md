# 可选本地网页工程流程

底层仍为Skill + 工作流 + 工具。网页用于查看、修改请求与记录同步，不需要独立模型服务；不自动执行EDA、编译、Wokwi、采购或烧录。用户直接点击/填写修改说明，宿主承担工程操作及证据整理。

## 启动与使用

```text
python <skill>/scripts/run_tool.py workflow check <工作流目录>
python <skill>/scripts/run_tool.py workflow serve <工作流目录> --port 8765
```

打开输出的`http://127.0.0.1:8765`。服务只绑定本机回环，不对局域网开放，不是云端发布。关闭终端或Ctrl+C停止。网页需此本地服务，不能双击HTML代替；保留原CLI无界面使用方式。本机安装版仍0.7，使用0.15便携包时传其明确路径。

真实案例只读种子位于`runtime/examples/workflow-project/ready`；先整体复制到自己的项目目录再运行，避免更改样例。其状态来自实际mixed-controller记录，未重新执行EDA/构建：用户pending、工厂D01～D04 open、实板未做、完整整板物理仿真未实现。历史日期为本地初始化时间，原工程日期/范围见证据。

点击阶段可见说明、阻塞项与哈希绑定产物；流程显示硬件盘点→需求→方案，电路/程序并行，Agent自测、用户验收、PCB、制造、实板和交付。PCB设计可先推进，定稿/制造不能以它代替用户验收。

0.12按用户要求改为水平展开的工作流画布：主线从左到右，不再向下折返。默认100%保证节点可读；拖动画布空白处或横向滚动查看后续，画布聚焦后方向键左右平移，Home/End到开头/末尾。“适应画布”查看整体依赖，“画布缩放”可回100%，“定位所选”回到当前节点。选择阶段后打开可收起的右侧详情面板，Esc可收起；手机同样保留横向画布，也可用“跳转阶段”直接查看。平移/缩放/展开详情不保存工程版本或改变验收状态。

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
