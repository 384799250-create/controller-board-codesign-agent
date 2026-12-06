# 多方案推荐与明确选择的执行证据

- `final-cli/`：最终版本的 8 个实际 CLI 流程；summary.json 对比实际退出码、报告状态与预期。
- `final-selection-regression/`：原有 11 个选型案例的实际回归；报价按记录日期回放，非市场价格。
- `python-tests.txt`：56 项 Python 测试真实输出。
- `stage-sha256.json`：本阶段代码及证据的内容摘要（证据原始字节，代码统一 LF；不含清单自身）。

`final-cli/primary/selection-report.md` 展示 N8R8 主推荐和 N16R8 备选。`choose-untested/` 展示选择未实板测试的 N16R8，并保留主推荐与优劣。`adaptation-needed/` 证明选择成功与工程适配是不同状态；没有配方时不输出 selected-spec.json。

历史 N8R8 验证来源是前阶段的真实报告，在 catalog/verification-cases.json 固定引用、哈希与范围；这不代表本阶段运行了 EDA。所有本阶段 EDA/编译/实板状态均为 not_run。

`cli/` 和 `selection-regression/` 是完善报告措辞前的实际执行快照，保留追踪；最终结果以上述 final 目录为准。

使用与规则见[选型说明](../../../docs/module-selection.md)，范围和验证见[阶段报告](../../../docs/verification/2026-12-06-recommendations.md)。
