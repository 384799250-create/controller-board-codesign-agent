# 主推荐、备选与明确选择验证

日期：2026-12-06；基线 `c496c6a`。本阶段实现多方案推荐和选择入口，覆盖范围保持 34 个 ESP32 模组；STM32 尚未开发。

## 最终行为

选型结果展示主推荐及最多三个备选，分别提供优势、取舍、资料来源、验证状态与后续计划。全部方案通过同样的硬约束。唯一主推荐仍按用户的容量/有效报价目标决定，已有 EDA 配方不改变主推荐。并列时保持无唯一主推荐，不按名字强行决定；候选少时不凑数。

例如 8MiB Flash、8MiB PSRAM 的需求给出 N8R8 主推荐与 N16R8 备选，说明后者多 8MiB Flash，同时保留温度、PSRAM 占脚、价格未知及需要适配等事项。Wi-Fi 小容量案例仍主推荐 C3-N4，S3-N8R8 可作为已有配方的备选，不因开发方便而取代 C3。

新增 `--choose-model`：可以明确选择未实板测试但满足需求的准确型号。选择保留原主推荐与比较理由。不存在或不满足当前硬约束的型号被拒绝；并列中的明确选择会消除对应待选问题。未展开的技术可行候选也可被选择，并出现在摘要中。

## 实际验证

- 56 项 Python 测试通过，新增覆盖备选容量差异、无历史测试的选择、历史范围/哈希、缺失历史不阻断选型、已有配方不偏置主推荐、全部备选遵守约束、真实价格差异、并列选择、隐藏候选选择、不可行选择拒绝、可读报告、CLI 与后续规划门禁。
- 8 个真实 CLI 流程通过：主推荐、选择 N16R8、N16R8 等待适配、选择已有配方的 N8R8、C3 多方案、并列、解决并列、GPIO35 与 R8 冲突拒绝。
- 原有 11 个选型案例回归通过，默认推荐/阻断结果保持一致。价格案例仍是固定日期的合成报价回归，不代表实时市场价格。

```powershell
python -m unittest discover -s tests -v
python tools/run-recommendation-examples.py --output work/recommendation-cases
python tools/run-selection-examples.py --output work/selection-regression
```

原始命令、退出码和 UTF-8 输出保存在[证据目录](../../artifacts/recommendations/2026-12-06/README.md)。可读样例见[主推荐与备选](../../artifacts/recommendations/2026-12-06/final-cli/primary/selection-report.md)和[选择未测试的 N16R8](../../artifacts/recommendations/2026-12-06/final-cli/choose-untested/selection-report.md)。

## 验证状态的边界

每个方案分别记录：资料 reviewed、生成配方支持、历史案例、本项目 this_project。历史 N8R8 案例引用已有真实 generation-report.json，固定 SHA256 和 GPIO4/5 外供电原型范围；历史格式检查的 1 warning 和 1 info 仍保留。所有选型报告中的本项目 EDA、格式、编译和实板均为 not_run。

缺少历史报告不阻止推荐；哈希不符时显示 hash_mismatch，不作为通过证据。历史测试不成为新项目的测试结果。原理图配方可用只说明有开发基础，还需核对本项目的支持范围并执行实际检查。

N16R8 可以选择并取得验证计划，但尚无已验证生成配方；请求工程交接时明确报 GENERATION_NOT_ADAPTED，不输出设计，不换回 N8R8。本阶段没有增加新的电路配方，没有运行 EDA、固件编译、制造或实板测试。

输入 schema 保持 selection_version=0.1，输出 report_version=0.2。新增 recommendations/primary_recommendation/objective_finalists；alternatives 在 v0.2 表示展开的非主推荐型号，读取旧报告的程序需区分版本。next_steps 是工作计划，尚不表示可以自动完成所有未适配型号的开发。
