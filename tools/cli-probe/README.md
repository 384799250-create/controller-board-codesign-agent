# CLI 能力验证脚本

本目录记录嘉立创 EDA 专业版 `4.1.126.e878aa07` 上的实际能力试验。它不是产品 Agent，也不是三个正式产品验收案例。

## 保存工程回读复验

要求：Windows、PowerShell 7、已安装并打开支持 CLI 的嘉立创 EDA 桌面专业版。使用本次固定工程快照；任意其他工程不保证具有相同文档 UUID。

1. 将 `artifacts/cli-probe/project` 整个文件夹复制到 EDA 的本地工程根目录下的新目录。测试机根目录由 `sys_FileSystem.getProjectsPaths()` 查得；不要覆盖已有工程。
2. 将下面的路径替换为本机真实路径，使用 `pwsh` 执行：

   ```powershell
   pwsh -File tools/cli-probe/verify-saved-project.ps1 `
     -CliPath 'D:/Embedded/software/LCEDA-Pro/lceda-pro.exe' `
     -ProjectFile 'C:/Users/<user>/Documents/LCEDA-Pro/projects/<probe-copy>/Codesign CLI Capability Probe 20261205.eprj3' `
     -EvidenceDirectory './work/cli-readback'
   ```

预期结果：

- `R1.1=RETURN`、`R1.2=LINK`、`R20.1=LINK`、`R20.2=RETURN`。
- 原理图 DRC 明细为空。
- PCB 保留两颗器件的位置和唯一 ID、6 条铜线和 1 个板框。
- PCB DRC 为 `passed`、`totalCount=0`、`failedItems=0`。
- 脚本关闭自己创建的隐藏会话，输出真实 JSON 与执行命令。用户原有窗口不会被关闭。

目录下 `steps/` 为本轮探索时实际调用的生成、放置、连接、PCB 和增量变更脚本，参数来自前一步真实输出。它们按顺序执行、有副作用，不能对最终快照盲目重跑。`verify-saved-project.ps1` 是独立回读复验入口，不会重新生成器件或走线。

## 重要限制

详见 [验证报告](../../docs/verification/2026-12-05-cli-capabilities.md)。本次 PCB 的编辑器 DRC 通过，但严格文件格式校验仍报告 5 项缺字段错误；不得据此宣称所有检查通过或工程可直接生产。没有执行自动布局、自动布线、ESP32-S3 电源/射频验证或实板测试。
