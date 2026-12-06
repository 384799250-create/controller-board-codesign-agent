# 运行时匹配执行证据

- `n16-cold/`：无缓存时实时匹配 N16R8，再生成与复验。
- `n16-warm/`：复用已成功缓存的定位身份，实时重新检查器件/符号/封装，再生成新工程并完整复验。
- `n8-regression/`：旧型号 N8R8 进入同一系列路径的实际回归。
- `discovery/`：已安装版本的 API 文档、N16R8 属性搜索空结果、关键词发现和几何差异的只读原始响应。
- `cache-snapshot/`：实际完整复验成功后保存的两个型号缓存；活跃缓存位于忽略的 work/ 目录。
- `summary.json`：从三个实际报告取得的身份、匹配来源和连接比较结果。
- `python-tests.txt` / `js-tests.txt`：61 项 Python 和 13 项 JS 测试真实输出。
- `cli/`：最终选择器和工程交接示例；`selection-regression/` 为原有 11 个选型案例的实际回归。
- `eda-detection.json`、`sessions-after.json`：版本检测与全部会话关闭证据。
- `stage-sha256.json`：代码与证据内容摘要，原始证据不做 Git 换行转换。

每个实际生成目录包含初始 plan.json、完整只读匹配报告 resolution-report.json、绘图所用 resolved-plan.json、module-configuration.json、generation-report.json，以及 project/ 和实际 BOM/网表/PNG。U1 的 CAD 身份只在实时查库后产生。

执行快照中的旧限制说明按原样保存；最新范围以[阶段报告](../../../docs/verification/2026-12-06-runtime-matching.md)为准。没有生成 PCB 或固件，也未做实板测试。
