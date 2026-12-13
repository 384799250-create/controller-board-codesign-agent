# Wokwi 配套用户仿真验收

主交付：嘉立创 EDA 原生可编辑工程，用于嘉立创比赛；仿真不替代硬件工程、制造审核或实板。

版本：mixed-controller-pcb-0.3.1；指纹：`5850d0507c1239c0ff881f7a522648874475436638e829b04c1bb9a61b061643`

Agent：passed；用户：pending。无真实用户反馈保持 pending。

测试对象：jlc_generated_pcb_with_separate_checks。

开发板模型只承担MCU执行；只有PCB原生/焊盘/CAM绑定检查才属于目标板验证。Wokwi不提供整板物理仿真。

## target_pcb · 核对实际目标PCB及接插件

先打开board-test/target-pcb.svg与pcb-test-report.md，核对目标板、J1供电/复位、J2四路、J3串口；确认这是要测试的嘉立创PCB版本。

预期：13器件、79焊盘、188铜线段、58过孔；10网/50有网接触点/70孔检查通过。此结果是文件/铜连接检查，不代表整板物理仿真或实板通过。

## manual · 手动四路与清零

本目标PCB的数字测试台：J3发送UART命令、J2.1～4观察输出。重新启动仿真，待READY 0000；依次按SET1～SET4并按QUERY，再按CLEAR。

预期：四灯依次亮，回复OK 1000/1100/1110/1111；STATE 1111；CLEAR后OK 0000/四灯灭。每次动作间隔小于5秒。

## timeout · 失联自动清零

本目标PCB的数字测试台：J3发送UART命令、J2.1～4观察输出。按CLEAR，按SET2，等待超过5秒（仿真时间），再按QUERY。

预期：先OK 0100，第2灯亮；随后TIMEOUT 0000/灯灭；QUERY为STATE 0000。

## vectors · 独立UART/GPIO向量

本目标PCB的数字测试台：J3发送UART命令、J2.1～4观察输出。重新启动仿真，待READY 0000，点击RUN；等待超过8秒仿真时间，查看Chips Console。

预期：8条FIXTURE PASS并出现FIXTURE COMPLETE: 8/8；非法SET 5返回ERR 1001；GPIO读数与响应一致。Agent执行不代替用户反馈。

## 模型覆盖

| 器件/位号 | 类别 | 限制 |
| --- | --- | --- |
| controller / U1 | behavioral_substitute | Actual N8R8 firmware executed by Wokwi S3 carrier; carrier USB/regulator are not target PCB components |
| output_header / J2 | behavioral_substitute | Input-only probes/indicators replace external high-impedance observations; no connector mechanics/load model |
| pulldown_1 / R3 | native | Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification |
| pulldown_2 / R4 | native | Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification |
| pulldown_3 / R5 | native | Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification |
| pulldown_4 / R6 | native | Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification |
| support_C1 / C1 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_C2 / C2 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_C3 / C3 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_R1 / R1 | native | Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification |
| support_R2 / R2 | native | Actual PCB 10k connection in Wokwi digital resistor model; no tolerance/current/thermal qualification |
| support_J1 / J1 | behavioral_substitute | Ideal aliases of actual PCB connector pins; no mechanical/contact model |
| support_J3 / J3 | behavioral_substitute | Ideal aliases of actual PCB connector pins; no mechanical/contact model |

待单独验证：C1/C2 供电去耦、C3 与 EN 复位瞬态。需电路分析和实板测量，不能以数字操作代替。

用户可用文字反馈场景、实际现象、问题及接受/拒绝；由宿主保存原反馈并导入版本记录，无需手写 JSON。
