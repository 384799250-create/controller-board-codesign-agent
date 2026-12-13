# 四路 N8R8 底板改版 · 0.3.1 固件验收

主交付是用于嘉立创比赛项目的**嘉立创 EDA 原生可编辑工程**。保留 hardware/jlc-project 完整目录，打开其中的 .eprj3，选择 Schematic1 → P1 及 PCB2。原理图有一条用于验证保留能力的 TEST NOTE，不是用户签字。PCB1 是空模板。J2 仍为 C492403，器件位置锁定。

| J2 物理针 | 输出 | U1 封装脚 | GPIO | 下拉 |
| --- | --- | --- | --- | --- |
| 1 | OUT_1 | 6 | 6 | R3 |
| 2 | OUT_2 | 5 | 5 | R4 |
| 3 | OUT_3 | 4 | 4 | R5 |
| 4 | OUT_4 | 7 | 7 | R6 |

1. 先核对 board-test/target-pcb.png 与 pcb-test-report.md。新版有 188 条原生铜线段（编辑器重开列出 184 条，另有 4 条可在原生文件核对的 0.1 mil 焊盘内短线）、79 个焊盘、58 个过孔。J3.3/4 为 UART TX/RX，115200。原板 GPIO4、6 对应的通道相反，不能使用 0.3.0 固件。
2. Wokwi for VS Code 使用 project 文件夹和已有许可；网页可在临时 ESP32-S3 项目中载入 diagram.json、自定义 uart-fixture 的 .chip.c 和 .chip.json，按 F1 选择 Upload Firmware and Start Simulation，加载 firmware-merged.bin。不要保存为公开工程。这里的 DevKit 是执行载体，按钮、指示灯与 UART 仪器是外部测试工具。
3. 待 READY 0000、PSRAM 8388608 后点 RUN。超过 8 秒仿真时间应见 FIXTURE COMPLETE: 8/8；非法 SET 5 不应改变输出。重启后按 SET1、SET2、SET3、SET4、QUERY、CLEAR，间隔小于 5 秒，应依次为 1000、1100、1110、1111、1111、0000。最后按 SET2，超过 5 秒后应清零，QUERY 返回 0000。
4. 告诉宿主实际操作和异常即可。新验收以对应 session.json 及原始证据为准。未收到反馈时用户状态 pending；Agent 自测无权代签。C1～C3 瞬态、带载、电源、射频、热、制造审核和实板验证另行记录。此包不代表厂方放行或赛事审核通过。
