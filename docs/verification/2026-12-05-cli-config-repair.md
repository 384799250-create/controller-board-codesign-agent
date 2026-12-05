# PCB 配置缺字段修复

日期：2026-12-05（Asia/Shanghai）。对象：CLI 两电阻试验工程，嘉立创 EDA 专业版 `4.1.126.e878aa07`。

**工程副本的 5 项严格格式错误已修复，并在重开、实际编辑与保存后复验通过。** 本次修复的是工程数据的兼容性；没有修改 EDA 程序、校验器或校验严格程度，也未确定厂商保存端为何首次生成缺字段记录。

## 修改内容

以安装版本 `doc format --class-name TPreference/TPrimitive/TDocHead` 为依据。

| 记录 | 补全值 | 来源与边界 |
| --- | --- | --- |
| PREFERENCE.preferenceConfig | 空字符串 | 本样本没有指定命名偏好来源；显式表示未命名来源，并已通过本机加载/编辑/保存测试。工具要求调用方明确提供此参数，不将空字符串推定为所有工程的正确值 |
| PRIMITIVE DRC / 0.display | true | 同文档 PRIMITIVE ALL / 0 的现有显示配置 |
| PRIMITIVE PROHIBITEDREGION / 0.display | true | 同文档未分层 PROHIBITEDREGION 的现有配置 |
| PRIMITIVE BOARDSHAPE / 0.display | true | 同文档 PRIMITIVE ALL / 0 的现有配置 |
| PRIMITIVE PARTITION / 0.display | false | 同文档未分层 PARTITION 的现有配置；保留隐藏状态 |

只向上述配置记录添加缺少的字段。原始 header、ticket、现有字段、器件、焊盘、铜线、网络、板框、符号封装和其余记录均不修改。回归测试逐字节比较所有未修改记录，并检查已修改记录只多出审计列出的字段。

## 实际验证

| 检查 | 结果 |
| --- | --- |
| 原始 PCB 严格格式校验 | 5 error、0 warning、1 info，未通过；历史证据保留 |
| 补全后严格格式校验 | `value.ok=true`，0 error、0 warning、1 info |
| 关闭并重新打开 | 成功；回读 R1/R20 的连接、身份、位置、6 段铜线和板框 |
| 原理图 / PCB DRC | 分别为无违规 / passed、0 违规、0 失败规则 |
| 显示过滤配置 | 与修复前完全一致 |
| 原生保存 | 保存后严格校验仍为 0 error、0 warning |
| 实际编辑再保存 | R20 从 x=800 临时移动到 820、保存，恢复 800 后再保存；关闭后严格校验仍通过 |
| 最终复验入口 | 包含严格格式门禁，实际执行成功并关闭所建会话 |
| 工具回归测试 | 3 项通过：修改范围、幂等与隐藏状态、拒绝未知版本/记录 |

唯一 info 为 `REF_UNVERIFIABLE`：单独校验 `.epcb2` 时，无法在同一文件内核实外部 Board 文档引用。没有关闭规则或降级 error；这条原有 info 不影响当前格式校验结果。

Gerber 导出另做了本样本的几何对照：8 个制造层一致。比较去除了注释中的生成时间与未使用的孔径声明，并将线性走线按端点和实际孔径比较，允许输出线段顺序变化。此对照只支持本样本的线性走线，不是通用 Gerber 解析或完整 CAM 检查。

## 工具与交付

- [配置补全工具](../../tools/cli-probe/normalize-pcb-config.py)
- [使用与复验说明](../../tools/cli-probe/README.md)
- [回归测试](../../tools/cli-probe/test_normalize_pcb_config.py)
- [原始 PCB 备份](../../artifacts/cli-probe/repair/PCB2.before.epcb2)
- [修复审计](../../artifacts/cli-probe/repair/repair-audit.json)
- [修复后的 PCB](../../artifacts/cli-probe/project/pcb/PCB2.epcb2)
- [真实执行证据](evidence/cli-config-repair)

工具拒绝原地修改、覆盖输出、未验证客户端版本、未验证 PCB editVersion、未知稀疏显示配置，以及没有现成显示取值来源的情况。默认不对整个工程应用泛化的“补默认值”。原始工程与所有历史失败记录保留，仓库主快照更新为补全后的版本。

## 适用范围

这证明当前版本和样本可以通过配置补全解决该错误；不证明厂商程序已经修复，也不保证未来版本不会重新出现类似缺项。Agent 后续集成时应在保存后重新严格校验，遇到超出此白名单的问题应中止并报告。

本次未涉及原理图 CANVAS 告警、自动布局布线、ESP32-S3 产品电路、固件或实板测试。
