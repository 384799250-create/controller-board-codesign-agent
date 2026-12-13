# Wokwi 配套用户仿真验收

主交付：嘉立创 EDA 原生可编辑工程，用于嘉立创比赛；仿真不替代硬件工程、制造审核或实板。

版本：devkitc-lm75b-v1-0x49；指纹：`a9804317191fdf682d3dbc687e936586f68dc896b5232025124fc15a6c520f05`

Agent：not_run；用户：pending。无真实用户反馈保持 pending。

测试对象：jlc_generated_pcb_with_separate_checks。

开发板模型只承担MCU执行；只有PCB原生/焊盘/CAM绑定检查才属于目标板验证。Wokwi不提供整板物理仿真。

采购板：ESP32-S3-DevKitC-1-N16R8 v1.1。自设计部分：嘉立创 EDA 温度扩展板。

合并 BIN SHA256：`496becfb046fdd54d0c6a28a743ec6e62e00853fc7fcdcbf78692dbd5a03c1f0`。以下均为操作步骤与预期，实际运行另见记录。

## target_pcb · 确认本版嘉立创扩展板

在 project 下打开 hardware/project 的完整副本中的 .eprj3，选择 Schematic1 → P1 和 PCB2，对照 hardware/pcb-check/target-pcb.png。开发板 J1.1、12、15、22 依次接扩展板 J1.1、2、3、4。

预期：J1.1→4 为 3V3 / SDA / SCL / GND；U1.7 接 VDD33，地址 0x49；U1.3 留空。

## startup · 从本版镜像启动

使用本包 wokwi.toml，或网页新建 S3 项目，重命名模板图后导入 diagram.json、lm75b.chip.c、lm75b.chip.json；编辑区按 F1 选 Upload Firmware and Start Simulation，加载 firmware-merged.bin。每次重启均重载该 BIN。

预期：KIT_TEMP SDA=8 SCL=9 ADDR=0x49 HZ=100000 PSRAM=8388608；先 PRIME DISCARD，再约每秒 TEMP 23.625 C。若看到 Hello 模板请停止重载。

## signed · 负温和边界

点 U1，故障保持 0。温度滑块先拖到最左端，再到最右端，各保持至少 3 个模拟秒。

预期：依次稳定为 TEMP -55.000 C、TEMP 125.000 C；滑块步进为 0.125 °C。

## disconnect · 设备不应答及恢复

将 U1 的故障滑块调至 1，等两个采样周期，再调回 0，保持 3 秒以上。

预期：失联期间 ERR IO 或 ERR TIMEOUT，不重复旧值；恢复后先 PRIME DISCARD 再显示当前温度。

## config · 配置异常

将故障滑块调至 2，等两个周期，再回 0。

预期：ERR CONFIG，恢复后重新 PRIME DISCARD 再读数。

## range · 非法寄存器值

先在正常状态读数，再将故障滑块调至 3，等两个周期，再回 0。

预期：注入 127 °C 的非法工作范围帧；ERR RANGE，恢复后先丢弃一次再读数。

## 模型覆盖

| 器件/位号 | 类别 | 限制 |
| --- | --- | --- |
| kit / 独立采购板 | native | 采购板为独立装配件。Wokwi 载体只执行数字部分，不能核实板卡版本、稳压器与布线。 |
| socket / J1 | behavioral_substitute | 四根虚拟连线代替线束及排针，不能测反插、压降、电容或接触。 |
| sensor / U1 | custom | 仅 Config/Temp 指针与读取、首读异常和测试故障。OS 空置；无阈值、模拟转换精度和热响应。 |
| pull_sda / R1 | native | SDA 外部上拉 4.7 kΩ；需测实际上升沿。 |
| pull_scl / R2 | native | SCL 外部上拉 4.7 kΩ；需测高低电平宽度。 |
| bypass / C1 | uncovered | 100 nF 去耦与实际供电瞬态需另验。 |

待单独验证：C1 去耦、开发板带载供电、线束与 I²C 波形、热响应和标定。数字场景不包含这些结果。

用户可用文字反馈场景、实际现象、问题及接受/拒绝；由宿主保存原反馈并导入版本记录，无需手写 JSON。
