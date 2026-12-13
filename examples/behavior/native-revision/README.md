# 嘉立创 EDA 原生增量改版 · N8R8 四路控制底板

先将 [ready](ready) 完整复制到短路径。用嘉立创 EDA 专业版打开 `ready/project/hardware/jlc-project/Codesign-mixed_hw-c574713f34.eprj3`，选择 **Schematic1 → P1、PCB2**。PCB1 与 Schematic1_1 是旧模板。要继续修改请使用另一份工程副本；原验收包校验每个文件的字节。

主控是 ESP32-S3-WROOM-1-N8R8 模组（C2913201），自设计的是嘉立创 EDA 原生底板。J2 仍为 C492403，四针依次接 GPIO6、5、4、7；U1 仅交换 GPIO4/6 的功能，J2 外部针序固定，J3 UART0 仍为 43/44。使用 **0.3.1** 配套固件，不能混用原版 0.3.0。[验收场景](ready/acceptance.md) · [灯位操作](acceptance.md) · [实际铜层图](ready/project/board-test/target-pcb.png)。

**网页每次重新开始都要重载 BIN。** 实测普通重启会编译模板并打印 `Hello, ESP32-S3!`。这时停止，在编辑区按 F1，选择 Upload Firmware and Start Simulation，加载 `ready/project/firmware-merged.bin`，确认 `READY 0000` 与 `PSRAM 8388608` 后再测。模板 diagram.json 重名可先改名，再导入本包的 diagram.json、uart-fixture.chip.c 与 uart-fixture.chip.json。查看 Chips Console，不需要保存或公开项目。不要把仿真载体当作目标板；此处数字测试台从原生 PCB 焊盘网络派生，板图是静态核对。四个场景由 Agent 实测，用户尚未反馈。C1～C3 瞬态、带载、RF、工厂和实板另验。

在仓库根或解包的 runtime 下离线运行第一条（Python 3.10+）。第二、三条仅完整仓库，完整模式另需 Shapely 2.1.2。它们复核已有证据，不会启动 EDA、重跑网页、烧录或取得用户/工厂批准。

```powershell
python -X utf8 examples/behavior/native-revision/verify.py
python -X utf8 examples/behavior/native-revision/verify.py --full
python -X utf8 examples/behavior/native-revision/workflow.py --artifacts artifacts/behavior/2026-12-13-native-revision --output work/native-flow-01
```

预期：offline_replay_passed，GPIO 6/5/4/7，J2 锁定，原生 188 段，编辑器 184 段，Agent passed、用户 pending、生产 blocked、实板 not_run。工作流重放生成 12 个版本；可用 `python -X utf8 -m codesign_agent workflow serve work/native-flow-01 --port 8765` 查看。工程更新命令、基线、错误案例与制造比较见[验证报告](../../../docs/verification/2026-12-13-native-revision.md)。

`ready/project/firmware-source` 是被测构建源快照；要核对头文件，在仓库中运行本例 `firmware/sync_contract.py` 并传入真实基线、网表导出和 SDK 配置，使用上文验证报告中的命令。准备其他改版若缺同一套证据，应保持待复验。
