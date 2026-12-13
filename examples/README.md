# 可复现测试案例规划

- [成品 ESP32-S3 开发板与嘉立创温度扩展板](behavior/devkit-temperature/README.md)：采购板准确修订、两个地址的原生 PCB、ESP-IDF 构建、I²C 模型与工程审核提案。
- [N8R8 原生改版](behavior/native-revision/README.md)：保留批注和锁定排针，在模组底板工程内修改通道并独立验证。

`specs/` 已包含 6 个可运行的规格模块合成案例，运行方式见 [规格说明](../docs/specification.md)。它们使用虚构器件与参数，不涉及机器猫或实际 ESP32-S3 模组，不等于完整 Agent 的三个端到端验收案例。

```powershell
python tools/run-spec-examples.py
```

预期行为由 `specs/expected.json` 声明；实际执行结果见 [2026-12-06 记录](../artifacts/spec-check/2026-12-06/summary.json)。冲突输入必须报出对应错误且不生成共享契约。以下完整产品测试仍待实现：

| 计划案例 | 输入 | 预期行为 |
| --- | --- | --- |
| 01 正常生成 | 支持的 ESP32-S3、音频、按键与灯光模块及功能需求 | 真实生成工程与配套固件，回读检查并实际编译 |
| 02 合法变更 | 在案例 01 上修改受支持的 GPIO 或外设配置 | 更新受影响的硬件与固件，保留锁定约束，输出差异并复验 |
| 03 冲突处理 | 带有 GPIO 冲突或电压不兼容的输入 | 定位冲突，给出原因，阻止错误成功交付 |

实现时每个案例附输入文件、工具与模型版本、安装和运行命令、预期结果及实际日志。预期结果不能作为真实工具输出替代执行。

后续补充真实硬件的仅硬件模式和第二组不同需求，验证工具可复用性。当前设计和模块测试不以机器猫为前提。

## 真实器件原理图适配器案例

`hardware/s3_gpio_breakout.json` 使用已核实的真实模组与排针，声明外接电源和 GPIO4/5 接口；`hardware/s3_gpio_changed.json` 改为 GPIO6/5。它们用于验证受限原理图配方，不是完整产品或实板可运行案例。

运行方法和范围见[原理图说明](../docs/schematic-generation.md)，[实际执行证据](../artifacts/schematic-generation/2026-12-06/README.md)与预期值分开保存。

## ESP32 选型案例

`selection/` 包含 11 个选型案例，覆盖经典 ESP32、C3、S3、外接天线、PSRAM/温度/引脚冲突、缺参、并列及报价。`expected.json` 是预期值；实际回放记录另存 `artifacts/selection/2026-12-06/replay/`。报价用例均为显式 test_fixture，固定日期回放，不代表市场价格。当前没有 STM32 目录或选型支持。

## 使用时匹配的新型号

`hardware/s3_n16r8_gpio.json` 把选定主控声明为 N16R8，没有写入 C 编号/符号/封装 UUID。运行 generate 后实时匹配，复用系列基础电路并回读验证；详细命令见[运行时匹配](../docs/runtime-matching.md)。

## 混合输入与制造实际案例

[behavior/mixed-controller](behavior/mixed-controller/README.md)从锁定C492403排针、主控未定出发，实际推荐N8R8并完成原理图、参考应用副本构建、两层PCB及制造文件验证。独立导出铜连通/钻孔检查与负向案例另有实际记录，实板仍待执行；不替代三个完整产品的广泛验收。
