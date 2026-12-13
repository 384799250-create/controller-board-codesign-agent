# 两块嘉立创 PCB 的波形复算记录

[验证范围](../../../docs/verification/2026-12-13-pcb-scope.md) · [可运行命令](../../../examples/behavior/pcb-scope/README.md) · [原始 ngspice 数据](../2026-12-13-pcb-electrical) · [测点、原生板和适用镜像](../2026-12-13-pcb-bench)

- en / kit：summary.json 为全部工况的读数和摘要，run.log 为脚本输出；workflow.json 为交付历史 v15 → v16 的摘要和复查结果，不是可独立启动的流程。各留一份完整回放（慢爬升、高电平过短）。其余可直接从原始归档重新生成。**没有仪器测量，没有实板、用户或制造批准。**
- web：本机浏览器的流程、四路板、温度板和手机截图，使用相同板版、记录与工况的试用流程，已与最终交付的波形清单核对。
- cli：合成 CSV 的实际命令参数、退出码、解析后的标准输出和错误流。在临时工作流副本上导入、复核并拒绝重复，不属于交付工程。
- repeat：另一个温度板 v16 副本重新调用 ngspice 的事件、旧规则误拒证据和修复后 v18 的复核。10 份旧记录归入历史，当前 10 份仍为仿真。
- checks：初期 JSON 字段顺序差异、工作流预期失败、稳定前与欠采样反例及修复检查。测试输出仅去除仓库绝对路径前缀、统一 UTF-8 / LF；保留原始失败。regression.json 为全仓日志的结果行及原始日志摘要，含本机路径的全量日志留在本地。

在仓库根执行以下命令，复算两份代表记录（需要 Shapely）。其余见上面的命令链接。

```powershell
$a = 'artifacts/behavior/2026-12-13-pcb-scope'
$b = 'artifacts/behavior/2026-12-13-pcb-bench'
python -X utf8 -m codesign_agent scope verify "$a/kit/bus-width" --plan "$b/kit"
python -X utf8 -m codesign_agent scope verify "$a/en/start-slow" --plan "$b/en"
```

SHA256.json 覆盖本目录除清单自身外的文件。文件哈希只用于字节核对。
