# Wokwi 配套用户仿真验收

主交付：嘉立创 EDA 原生可编辑工程，用于嘉立创比赛；仿真不替代硬件工程、制造审核或实板。

版本：mixed-controller-wokwi-0.1；指纹：`976e9f1e8a5ee98d86747eb52c15d377fa5efb23c9fce32da74842686d6458db`

Agent：passed；用户：pending。无真实用户反馈保持 pending。

## manual · 手动四路与清零

重新启动仿真，待READY 0000；依次按SET1～SET4并按QUERY，再按CLEAR。

预期：四灯依次亮，回复OK 1000/1100/1110/1111；STATE 1111；CLEAR后OK 0000/四灯灭。每次动作间隔小于5秒。

## timeout · 失联自动清零

按CLEAR，按SET2，等待超过5秒（仿真时间），再按QUERY。

预期：先OK 0100，第2灯亮；随后TIMEOUT 0000/灯灭；QUERY为STATE 0000。

## vectors · 独立UART/GPIO向量

重新启动仿真，待READY 0000，点击RUN；等待超过8秒仿真时间，查看Chips Console。

预期：8条FIXTURE PASS并出现FIXTURE COMPLETE: 8/8；非法SET 5返回ERR 1001；GPIO读数与响应一致。Agent执行不代替用户反馈。

## 模型覆盖

| 器件/位号 | 类别 | 限制 |
| --- | --- | --- |
| controller / U1 | native | ESP32-S3 CPU/UART/GPIO/Flash/PSRAM; devkit model, not exact module, RF or power/thermal validation |
| output_header / J2 | behavioral_substitute | Input-only probes/indicators replace external high-impedance observations; no connector mechanics/load model |
| pulldown_1 / R3 | uncovered | Physical 10k pulldown tolerance/reset/power-off behavior not modeled; requires hardware measurement |
| pulldown_2 / R4 | uncovered | Physical 10k pulldown tolerance/reset/power-off behavior not modeled; requires hardware measurement |
| pulldown_3 / R5 | uncovered | Physical 10k pulldown tolerance/reset/power-off behavior not modeled; requires hardware measurement |
| pulldown_4 / R6 | uncovered | Physical 10k pulldown tolerance/reset/power-off behavior not modeled; requires hardware measurement |
| support_C1 / C1 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_C2 / C2 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_C3 / C3 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_R1 / R1 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_R2 / R2 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_J1 / J1 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |
| support_J3 / J3 | uncovered | Physical support/connector/bias/power behavior is absent from digital diagram; JLCEDA native identity retained, requires separate electrical/board verification |

用户可用文字反馈场景、实际现象、问题及接受/拒绝；由宿主保存原反馈并导入版本记录，无需手写 JSON。
