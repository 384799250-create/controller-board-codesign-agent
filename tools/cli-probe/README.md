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
- 打开前的严格 PCB 文件格式检查通过；脚本检查嵌套 `value.ok`。
- 脚本关闭自己创建的隐藏会话，输出真实 JSON 与执行命令。用户原有窗口不会被关闭。

目录下 `steps/` 为本轮探索时实际调用的生成、放置、连接、PCB 和增量变更脚本，参数来自前一步真实输出。它们按顺序执行、有副作用，不能对最终快照盲目重跑。`verify-saved-project.ps1` 是独立回读复验入口，不会重新生成器件或走线。

## 重要限制

首次验证发现的 5 项 PCB 配置缺字段错误已通过 [限定版本的兼容修复](../../docs/verification/2026-12-05-cli-config-repair.md)解决，仓库当前快照为修复版。修复与本次测试不代表工程可直接生产；没有执行自动布局、自动布线、ESP32-S3 电源/射频验证或实板测试。

## 已知版本的配置补全

Python 3.10+，仅支持已验证的 `4.1.126.e878aa07`。须关闭对应工程并使用副本；工具拒绝原地写入和覆盖已有输出。`--preference-config=` 明确指定空的偏好来源，只适用于本次未指定命名来源的样本；已有命名来源应按真实配置提供，不能任意替换。

```powershell
python tools/cli-probe/normalize-pcb-config.py `
  --input artifacts/cli-probe/repair/PCB2.before.epcb2 `
  --output work/repaired/PCB2.epcb2 `
  --client-version 4.1.126.e878aa07 `
  --preference-config=
```

输出文件旁生成 `.repair.json` 审计，记录输入/输出 SHA256 和字段来源。显示值取自同文档现有配置，保留隐藏分区的 `false`，不统一改为 `true`。未知版本、未知稀疏记录或缺少显示默认值时拒绝猜测。

将输出放入关闭的测试工程副本对应 PCB 位置后，先执行真实 `format validate`，再运行回读脚本。该补全工具本身不能代替 EDA 校验、DRC 或实板测试。

工具回归测试：

```powershell
python tools/cli-probe/test_normalize_pcb_config.py
```

本次 Gerber 几何对照的复验命令（仅支持这个线性走线样本，不是通用 CAM 工具）：

```powershell
python tools/cli-probe/steps/compare-repaired-gerbers.py artifacts/cli-probe/repair/exports
```
