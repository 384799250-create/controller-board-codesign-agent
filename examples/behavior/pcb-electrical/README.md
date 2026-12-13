# 嘉立创目标板局部电路分析

本例用同一版本的设计约束、嘉立创原生 PCB2、焊盘回读、PCB 网表、制造 ZIP 和原始 Gerber，分别验证 [0.14 N8R8 四路控制底板](../native-revision/README.md) 和 [0.15 LM75B 探头](../devkit-temperature/README.md)。温度扩展板由 DevKitC-1-N16R8 v1.1 供电。它是采购件，嘉立创原生可编辑工程对应扩展板。用户不需要填写参数文件。

## 直接查看

从仓库或便携包的 runtime 进入 [归档](../../../artifacts/behavior/2026-12-13-pcb-electrical/README.md)。本地打开 [底板波形](../../../artifacts/behavior/2026-12-13-pcb-electrical/en/index.html) 或 [扩展板波形](../../../artifacts/behavior/2026-12-13-pcb-electrical/kit/index.html)，选择不同工况，切换局部放大，移动指针或按左右键读取相邻时间区间。图表保留采样点，网页显示四舍五入；复算用压缩的原始数值。只读网页无需网络、EDA、SDK 或仿真服务。请保留完整目录以打开原始文件和铜层图。GitHub 在线请看 [底板表格](../../../artifacts/behavior/2026-12-13-pcb-electrical/en/circuit-report.md) 和 [探头表格](../../../artifacts/behavior/2026-12-13-pcb-electrical/kit/circuit-report.md)。

## 复核已有证据

在仓库根或便携包 runtime 下运行。验证环境 Python 3.12.10、Shapely 2.1.2；Pillow 12.3.0 用于生成可选 PNG。仅回放无需安装 ngspice。

```powershell
python -X utf8 examples/behavior/pcb-electrical/verify.py
```

预期退出 0。检查 90 份文件、重新解析两块嘉立创原生 PCB，重算 CAM，逐点复核 22 个工况；再检查同版合并固件、ELF 内实际 GPIO 或 I²C 配置及温度板 SDK 选择。输出 waveforms_verified 和 review_required 同时成立：能复算这些结果，仍有 5 + 4 个压力工况需确认。不是制造与实板通过。

## 在新目录求解

先从 [ngspice 官方发行页](https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/) 获取工具并核对来源。本次为 47 Windows x64 控制台版，保留其完整运行目录，按本机实际位置设置路径。不接受外来 SPICE 文本或自动下载执行程序。以下从仓库根运行；便携包也可用 scripts/run_tool.py 替换 `-m codesign_agent`，并指向 runtime 内的清单与规格。

```powershell
$solver = 'D:/tools/Spice64/bin/ngspice_con.exe'
$board = 'examples/behavior/native-revision/ready/project'
$probe = 'examples/behavior/devkit-temperature/ready/project'
python -X utf8 -m codesign_agent circuit run "$board/board-test/pcb-test-manifest.json" --design "$board/design.json" --ngspice $solver --output work/board-test-01
python -X utf8 -m codesign_agent circuit run "$probe/hardware/pcb-test-manifest.json" --design "$probe/design.json" --ngspice $solver --output work/probe-test-01

python -X utf8 -m codesign_agent circuit verify "$board/board-test/pcb-test-manifest.json" --design "$board/design.json" --study work/board-test-01
python -X utf8 -m codesign_agent circuit verify "$probe/hardware/pcb-test-manifest.json" --design "$probe/design.json" --study work/probe-test-01
```

- run：0 表示所列模型均未超限；1 表示计算完成但至少一个工况需工程复核，本例两个 run 都预期为 1；2 表示异常，不得引用为有效分析。需要新目录，失败保留已生成的输入和诊断。
- verify：0 表示本次输入和已保存波形、读数、结论与图表一致；2 表示复算或版本校验失败。既不运行外来脚本，也不把旧日志作为新求解。不同平台/版本如改变 CAM 的几何序列或数值序列化，需在对应环境核实差异。
- 两条 circuit 命令不依赖固件生成，一键案例另查已编译的镜像。全量变更需先从嘉立创工程导出该版文件。时钟、供电、线束、器件或模型变更应重新审查输入范围与测量条件，不能套用示例参数。

## 适用范围

仅支持上述两类已审查拓扑、标称值、供电与总线预算。求解的是从实际板提取的局部 R/C，一次只施加一种激励。仿真包含 25 °C 理想元件、容差边界与明确的敏感性假设，不是整板器件级仿真。Wokwi 数字交互、嘉立创制造审核、用户反馈和实板测试另行记录。具体数字、依据、未建模项与下一步见[验证报告](../../../docs/verification/2026-12-13-pcb-electrical.md)。

## 在横向流程里查看

从仓库根或便携包 runtime 运行 `python -X utf8 examples/behavior/pcb-electrical/workflow.py kit --output work/probe-flow-01`，再执行 `python -X utf8 -m codesign_agent workflow serve work/probe-flow-01`。底板将 kit 改为 en，并使用新目录。点击“局部电路分析”，即可从待办跳到对应波形。见[版本、真实重算与离线复核](../../../docs/workflow-web.md)。
