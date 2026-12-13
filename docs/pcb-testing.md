# 测试嘉立创 EDA 生成的目标 PCB

用户要测试生成的PCB及对应电路/固件。测试以目标板的原生工程、物料、焊盘网络和铜连接为准，不能拿通用开发板运行同一份代码代替目标PCB验收，也不能仅把外观换成自定义PCB图片。本项目仍面向嘉立创比赛和原生工程交付，跨主控/固件独立选项保持。

## 当前实际能力

`pcb-test` 支持混合四路逻辑板和 LM75B 扩展板，限定嘉立创 EDA Pro 4.1.126 文件方言。直接解析PCB2.epcb2中嵌入封装、器件、焊盘网络、铜线段、过孔、板框和铺铜定义；与实际回读和PCB导出网表核对，再重新执行独立Gerber铜区/镀铜孔连通检查。不是任意PCB仿真器，也不自动认证外部导出/报告来源。

```text
python <skill>/scripts/run_tool.py pcb-test <pcb-test-manifest.json> --output <new-report-dir>
```

清单由宿主准备，用户不写JSON。`pcb_test_version=0.1`，`profile=mixed-controller-4.1.126` 或 `devkit-lm75b-4.1.126`，files逐项为role/path/sha256：pcb_native、pcb_readback、pcb_netlist、fabrication和gerber。后两项为同目录的fabrication.zip/gerber.zip（本例CAM适配约定）。源文件哈希变动先拒绝；即使更新哈希，也会实际核对PCB/回读/网络和制造铜连接，不只读旧passed标志。检查通过exit0只表示这些有限文件/连接检查完成；不等于用户验收、制造放行或可生产。错误返回2。重跑用新输出目录。

CAM实际运算需要可用shapely；缺依赖明确报错，不假通过。SVG视图从实际铜区、孔和焊盘坐标生成，Pillow可选输出PNG；视图是静态核对资料，不是物理仿真。原生适配目前只处理本例顶面器件、圆孔及矩形/椭圆焊盘和板框；坐标回读0.1mil量化的比较容差不能作为CAM连接或制造公差。未支持的文件/板型应由宿主扩展适配并验证，不能删除器件/强换主控来迎合案例。

## 四类证据

| 测试 | 输入和输出 | 能证明的范围 |
| --- | --- | --- |
| 目标PCB/CAM | 原生epcb2、准确位号/物料、物理焊盘、铜区/走线/镀铜孔 | 文件对应关系、网络导通/隔离、孔注册与本例板框 |
| 局部电路分析 | 实际 PCB 网表的 R/C 值、容差、器件身份、连接及边界条件 | pcb-test 输出理想估算；circuit 另做有限拓扑瞬态与敏感性分析，不是整板电气合格判定 |
| 固件数字行为 | 对应BIN与由PCB网络生成的Wokwi测试台 | 在MCU执行模型上的UART/GPIO等所测行为；开发板USB/稳压器不计入目标PCB |
| 实际电气/实板 | 模型/测量的电源、EN/BOOT、带载输出、RF/热/加工焊接 | 只有相应分析或实际执行之后才更新；其他项不能代替 |

本例R1=10kΩ/C3=1µF，理想RC时间常数10ms，90%充电约23.026ms。R3～R6高电平3.3V时理想每路0.33mA。这些从实际网表限定值计算，不是电源爬升、MCU EN门限、ESR/漏电、GPIO驱动、PCB寄生或实测结果。本例没有可用且经验证的完整N8R8混合信号/布局寄生模型，整板物理仿真仍未实现。进一步的器件级仿真需真实器件模型及供电/负载条件，实板测试表在mixed-controller/physical-test.md；不能以检查清单替代执行。

## PCB派生的Wokwi测试台

`examples/behavior/mixed-controller/pcb-test/prepare.py` 先执行目标PCB检查，再从其真实网络生成diagram，绑定原生PCB、回读、PCB网表、原理图脚别名来源、CAM和报告。R1～R6的实际10k连接都在数字模型中，J3作为串口测试入口，J2.1～4为观察端；C1～C3瞬态未覆盖。MCU仍需Wokwi原生执行模型承载，这不等于目标板的完整硬件。

```text
python <runtime>/examples/behavior/mixed-controller/pcb-test/prepare.py --artifacts <archived-case> --output <new-staging>
python <skill>/scripts/run_tool.py simulation prepare <new-staging>/candidate.json --output <new-session>
```

simulation格式0.2增加pcb_test：report_file、source_files、terminal_map、modeled_resistors和pin_reference。全部有网物理端点必须映射到模拟端点或显式null；不同PCB网络不能在数字测试台短接，同网映射不能断开，真实电阻不能漏掉/改值，MCU物理脚与GPIO/原理图别名必须对应。PCB导出网表空脚名时用来源原理图核实，不猜脚别名。报告仍是宿主执行记录，工具不认证报告真伪；重做CAM用pcb-test本命令。

0.1旧包保持可读，报告明确`firmware_interface_only`，即使填满Agent/用户记录也不会再设置允许PCB定稿标志。0.2目标板记录从空观察开始，不继承旧8/8。用户未反馈仍pending，模型不完整、工厂/实板待办分别保留。随包`pcb-test/ready`可整体移动复核，`project/board-test/pcb-test-manifest.json`支持在仓库外重新运行实际CAM检查。

## 当前交付限制

Wokwi不能直接导入嘉立创eprj3/epcb2进行整板物理仿真。当前交付是“实际PCB/CAM测试 + 对应数字行为测试 + 明确的电路分析/未测项”，尚未实现用户要求中的完整整板电气/物理模拟。测试结果不表示已下单、烧录、生产放行或实板通过，也不表示赛事报名/审核完成。

## 0.14 的 188 与 184

N8R8 改版仅在明确使用 mixed-4.1.126-pad-stubs 时容许重开 API 少列四条 0.1 mil 焊盘内微线，逐条核对原生 ID、端点、层、宽度、网络、R3～R6 的同网焊盘及相邻实线；原始 editor 回读另存。未指定该规则时仍要求逐段一致。独立 CAM 和实际 DRC 分开，不能用减去固定数目或忽略短线代替。历史原板是 189/185。详见[实测](verification/2026-12-13-native-revision.md)。

## 0.15 的温度扩展板

[实测](verification/2026-12-13-devkit-temperature.md)以 PCB2 为准：4 网、17 个有网焊盘，另有 U1.3 隔离，7 个过孔和 4 个排针孔。检查板框、顶底层铜、不同网络的隔离、未归属铜岛、钻孔注册、阻焊和钢网形状。独立 `pcb-test` 使用五份文件，另在完整硬件核验时对照 IPC-D-356A 与飞针导出；没有对实板做飞针测试。

`verify.py` 基础模式重读实际工程和已有报告；`--full` 重新计算五份 CAM 并核对两版差异。离线运算需要 Shapely 2.x，可选 Pillow 输出 PNG；生成新板或执行改版需要两者。接线、上拉与 C1 需要另行验证，见[实板验收单](../examples/behavior/devkit-temperature/assembly.md)。

## 0.16 局部电路分析

[两块目标板和使用示例](../examples/behavior/pcb-electrical/README.md) · [实际数据及来源](verification/2026-12-13-pcb-electrical.md)。从同一版 PCB 清单与规格调用：

```text
python <skill>/scripts/run_tool.py circuit run MANIFEST --design SPEC --ngspice EXE --output NEW
python <skill>/scripts/run_tool.py circuit verify MANIFEST --design SPEC --study NEW
```

run 始终重算 CAM；只用工具生成的固定电路，外部控制台程序在 20 秒单次超时内输出波形。0 表示有限筛查未超限，1 表示计算完成但有风险或模型边界需要复核，2 表示异常。verify 不启动求解器，逐项比对版本、原始曲线、解析解、读数、结论和网页；退出 0 仅说明复算一致，异常为 2。查报告的 review 与 notes，按对应测点安排实测。换板、改网、改料或改变测试条件后重新核实。

## 0.17 同版工作流

[命令和案例](workflow-web.md)将两块板的已核实分析分别导入工作流，允许在独立新目录完整求解、核对旧版或回放曲线。导入需要有相应 PCB 检查和设计规格；替换 PCB 或改变相关条件必须复验，不能直接贴原记录。测试对象与嘉立创原生工程的关系不变。

## 0.18 从导出文件到板上位置

[两块目标板的操作与命令](../examples/behavior/pcb-bench/README.md) · [实测范围与失败记录](verification/2026-12-13-pcb-bench.md)。先重算 PCB/CAM，再核对 Gerber ZIP 中的 FlyingProbeTesting.json 与单板 IPC-D-356A 接触记录。原生物理 ID 和位置都要匹配；不能只比网名、逻辑脚数或记录数量。

四路 N8R8 新版 J2.1～4 为 **GPIO6/5/4/7**。旧 mixed-controller/physical-test.md 的 GPIO4～7 是历史接线。U1.41 对应 9 个实体接地焊盘，装配后不可从正面直接探测。温度扩展板 U1.7 接 VDD33，U1.3 悬空，不得把飞针导出的 NET_1 当作可接线信号。板面图从元件面俯视，过孔仅供定位，不能默认可下针。IPC 接触核对不解读全部线段、光圈和阻焊，不替代独立 CAM、DFM 或实物飞针。

`bench prepare` 生成计划，`bench verify` 从包内输入重算并比较网页、清单、坐标与计划；`workflow check-bench` 复查某版工作流证据及当前制造审核中所列单板 IPC。退出 0 仅表示相应步骤完成，异常为 2。单独计划无制造审核上下文。记录实板时保留板号、批次、环境、仪器、适用镜像及原始证据，不能把打印空表或仿真波形记为实测。

## 0.19 把仪器导出对应到本版计划

见[接线、单位、命令与读数](../examples/behavior/pcb-scope/README.md)及[实际验证记录](verification/2026-12-13-pcb-scope.md)。先用 bench verify 重建本版计划。明确板号、探头、参考地、通道和工况，按实际来源处理。温度板地在 J1.4，四路板地在 J1.2。未提供实物记录时，只能展示模拟或合成参考。工况模拟不是板上逐点的实际电压。

scope capture 接收独立原始 CSV，scope replay 仅从本版局部电路的原始曲线取样，scope verify 重新计算并比对。保留所有 flags（风险）与 issues（资料缺口），检查最坏区间、供电和采样分辨率。退出 0 不等于符合设计。波形只能补充步骤，不能证明整项实测、Wokwi、用户或制造通过。
