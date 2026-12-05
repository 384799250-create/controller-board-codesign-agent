# 嘉立创 EDA CLI 首次环境预检

日期：2026-12-05（Asia/Shanghai）。结论：**当前环境被旧版本阻塞，尚不能完成 CLI 工程能力验证。**

历史记录：上述结论对应升级前的 `3.2.166`。用户随后升级至 `4.1.126`，后续结果见 [CLI 能力验证报告](2026-12-05-cli-capabilities.md)，不以新结果覆盖本次真实失败记录。

本报告记录实际观察；官方文档列出的能力不计为本项目实测通过。

## 安装与工具来源

| 项目 | 实际结果 |
| --- | --- |
| 发行版 | 中国大陆版 `lceda-pro` / 嘉立创 EDA 专业版 |
| 注册表显示版本 | `3.2.166` |
| 可执行文件 ProductVersion / FileVersion | 均为 `3.2.166` |
| 注册表安装路径 | `D:/Embedded/sofy/LCEDA-Pro/` |
| 规范化安装路径 | `D:/Embedded/software/LCEDA-Pro/` |
| 可执行文件 | `D:/Embedded/software/LCEDA-Pro/lceda-pro.exe` |
| 路径差异原因 | `D:/Embedded/sofy` 是指向 `D:/Embedded/software` 的目录联接，不是两个安装 |
| 原生 PowerShell PATH 检测 | 未找到 `lceda-pro` 或 `easyeda-pro` 命令 |
| `version` 文件原文 | `v41.2.1-jlc-sa-win-x64.2`；不能将此字符串当作 EDA 产品版本 |
| 官方 Skill 标注的 CLI 最低版本 | `4.1.70`；本机产品版本不满足 |

本次查阅的官方仓库：[easyeda/easyeda-cli-skill](https://github.com/easyeda/easyeda-cli-skill)。固定提交：[`0b00b83a75f171301ebe4a786ae7ed298a4ab0d8`](https://github.com/easyeda/easyeda-cli-skill/tree/0b00b83a75f171301ebe4a786ae7ed298a4ab0d8)。

## 执行过程

1. 通过 Windows 卸载注册信息定位安装，再读取可执行文件 `VersionInfo` 交叉核对产品版本。
2. 克隆官方 Skill 到本机工作目录，不作为本项目原创代码提交。
3. 调用官方 PowerShell 检测器：

   ```powershell
   powershell.exe -NoProfile -File work/easyeda-cli-skill/scripts/detect-easyeda-cli.ps1 -TimeoutSec 15
   ```

   失败：系统禁止执行脚本，错误标识为 `UnauthorizedAccess`。未修改执行策略。

4. 改用 Git for Windows 自带的 Bash。为避免 Git 检出的 CRLF 干扰，将官方 `.sh` 检测脚本只转换换行符后复制到工作目录；检测逻辑未改动。在这次 PowerShell 命令的进程环境中临时加入安装目录，没有修改用户或系统 PATH：

   ```powershell
   $env:PATH = 'D:\Embedded\sofy\LCEDA-Pro;' + $env:PATH
   & 'C:\Program Files\Git\bin\bash.exe' --noprofile --norc work/detect-easyeda-cli.sh --timeout 15
   ```

5. 检测器内部实际探测命令为：

   ```text
   D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --help
   ```

   未获得 CLI 帮助或命令清单。检测器仅保留首行诊断：`loading sqlite3 on platform win32 arch x64`。不能据此认定 SQLite 故障，也不能认定是唯一失败原因；原始 JSON 未保留完整命令输出与探测退出码。

6. 结束时检查 EDA 进程列表，无仍运行的 `lceda-pro` / `easyeda-pro` 进程。没有创建或关闭任何 CLI 工程会话。

## 如何解读检测器输出

原始输出见 [easyeda-detection.json](evidence/easyeda-detection.json)。检测器返回退出码 0 与 `ok:true`，仅证明检测到了安装。

该 Bash 检测器在帮助探测失败时输出 `selected.cliCapable:null`、`selected.probed:false`，虽然本次调用确实触发了帮助探测。因此不能仅按 `probed:false` 推断没有尝试，也不能按顶层 `ok:true` 宣称 CLI 可用。

原始输出的 `onPath:true` 只反映测试命令临时加入安装目录后的环境。`version` 为空表示没有从 CLI 帮助读取到版本；产品版本的独立证据是 Windows 注册信息和文件版本，均为 `3.2.166`。

## 能力矩阵

| 验证项 | 本次状态 | 证据与限制 |
| --- | --- | --- |
| 安装定位与产品版本 | 已确认 | 注册信息、文件版本、目录联接检查 |
| `--help` 提供 CLI 命令 | 未通过可用性确认 | 实际探测未获得命令帮助；产品版本低于文档门槛 |
| `doctor` / endpoint / bridgeVersion / versionMatch | 未执行、未知 | 版本门槛未满足，未继续调用 |
| `mode query` 运行模式 | 未执行、未知 | 同上 |
| 内置 `doc api` / `doc format` | 未执行 | 尚未证明当前程序支持 CLI |
| 创建原理图与工程 | 未执行 | 无生成工程 |
| 保存、重开、回读连接 | 未执行 | 无文件产物 |
| 网表与 BOM 导出 | 未执行 | 无导出产物 |
| ERC/DRC 与错误检出 | 未执行 | 无检查结果 |
| Source API 与持久化/一致性等待屏障 | 未执行 | 尚未查询安装版本 API |
| PCB、Gerber 等制造文件 | 未执行 | 不推定支持或不支持 |

## 升级后的继续验证顺序

1. 由用户从[官网下载页](https://lceda.cn/page/download)升级桌面专业版，满足官方 CLI 最低版本要求，并打开客户端。
2. 重新运行官方检测器，读取实际 `--help`，记录 CLI 产品版本。
3. 按安装版本帮助执行 `doctor`、`mode query` 和 `session list`，确认桥接、版本一致性和运行模式。
4. 查询实际 `doc api` / `doc format`，确定项目、文档、器件、导线、保存与检查接口的签名。
5. 在独立测试工程中创建最小电路，等待所需持久化与读模型一致性屏障，再检查磁盘文件与网表连接。
6. 保存并重新打开工程，验证数据没有丢失；导出 BOM/网表，运行实际可用的规则检查。
7. 引入一个明确的连接或电气错误，验证检查工具确实发现问题；记录能力限制和失败案例。
8. 关闭本次创建的 CLI 会话，保留用户原有会话；将工程、命令和真实结果提交仓库。

官方 Skill 的最低版本是兼容性前置条件，不代表满足版本后以上全部项目必然可用；必须逐项实测。
