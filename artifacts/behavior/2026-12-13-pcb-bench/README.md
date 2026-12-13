# 0.18｜嘉立创原生 PCB 测点归档

[开发与复验说明](../../../docs/verification/2026-12-13-pcb-bench.md) · [命令](../../../examples/behavior/pcb-bench/README.md) · [计划身份和阶段](results.json) · [文件清单](SHA256.json)

| 版本 | 待测清单 | 定位与坐标 | 附属资料 |
| --- | --- | --- | --- |
| N8R8 四路底板，固件 0.3.1 | [纸面 5 页](en/checklist.pdf) · [文字](en/checklist.md) | [板面](en/index.html) · [CSV](en/points.csv) | [记录](en/plan.json) · [复算输入](en/sources.zip) |
| 0x49 温度扩展板，100 mm | [纸面 3 页](kit/checklist.pdf) · [文字](kit/checklist.md) | [板面](kit/index.html) · [CSV](kit/points.csv) | [记录](kit/plan.json) · [复算输入](kit/sources.zip) |
| 同一探头，75 mm 仅硬件 | [文字](hwonly/checklist.md) | [板面](hwonly/index.html) · [CSV](hwonly/points.csv) | [记录](hwonly/plan.json) · [复算输入](hwonly/sources.zip) |

整目录下载后在浏览器打开相应 index.html，GitHub 文件页显示源码。独立图不带审核清单；两份纸面 PDF 从 v15 工程工作流生成，包含对应的审核文件核对范围。用 0.18 版工具在仓库根执行 `python -X utf8 -m codesign_agent bench verify artifacts/behavior/2026-12-13-pcb-bench/kit`；可把 kit 换为 en 或 hwonly。它验证输入与四份生成文件，非 PDF 或实物验收。完整嘉立创原生可编辑工程与制造候选另见案例目录。

[画布](web/workflow.png) · [四路底板](web/en.png) · [模组底部](web/exposed.png) · [温度板](web/kit.png) · [手机](web/mobile.png) · [测试步骤](web/kit-steps.png) · [压力工况](web/bus-width.png) · [仅硬件](web/hwonly.png)

[首次 11/12](bench01.txt) · [区分缺件错误后 12/12](bench02.txt) · [加入审核换版及误用证据检查后 14/14](bench03.txt)。测试日志仅将本机仓库路径替换为 `<repo>`。没有实测、制造或用户审批。文件 SHA256 只证明字节相同，不认证外部流程。
