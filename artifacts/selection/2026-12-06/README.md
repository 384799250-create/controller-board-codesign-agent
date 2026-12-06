# ESP32 选型执行证据

- `sources/`：三个乐鑫官方模组手册的实际文本摘录，附 URL、版本、页码、获取日期和原 PDF SHA256。
- `replay/`：11 个案例在明确日期的实际选择结果；`summary.json` 比较实际与预期。报价为合成测试，不是市场价格。
- `final-handoff/`：最终 CLI 选型报告（JSON/Markdown）及通过交接门禁的详细电路规格。
- `not-adapted/`：C3 选型成功但没有生成配方；交接阻断且没有 selected-spec.json。
- `unknown-memory-cli/`：缺少 PSRAM 需求时，真实 CLI 输出待确认问题，未输出设计。
- `selected-plan/`：通过 --selection 的规划，保留选型来源及规则结果。
- `selected-eda/`：经选型门禁实际生成的原理图工程、BOM、网表、PNG、逐项检查和原始 CLI/API 响应。
- `*-command.json`：上述入口的实际命令、时间、退出码和输出。
- `python-tests.txt` / `js-tests.txt`：46 项 Python 与 4 项 JS 测试输出。
- `eda-detection.json` / `sessions-after.json`：工具版本与会话清理证据。
- `stage-sha256.json`：代码（换行统一为 LF）及证据原始字节摘要，不含清单自身。

`handoff/`、`unknown-memory/` 为早期真实执行的中间输出，保留用于追踪；最终可读报告和完整来源字段以上述最终目录为准。`selected-eda/plan.json` 是真实执行时的规划快照，电路与最终交接规格一致；之后补充的只读报告来源字段不改写历史执行结果。

完整范围与结果见[阶段报告](../../../docs/verification/2026-12-06-module-selection.md)；使用见[选型说明](../../../docs/module-selection.md)。当前选型支持 34 个 ESP32 模组，实际原理图生成仍只有 N8R8 的受限配方。STM32 尚未开发。
