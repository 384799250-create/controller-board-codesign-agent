# Skill 安装与调用

产品由 Skill 指令、宿主任务工作流和确定性工具组成。版本化源入口在 `skills/controller-board-codesign/`；源目录借用仓库代码，发布时打包为自带 runtime 的完整 Skill。不要只把 SKILL.md 复制给另一台机器。

## 打包与安装

在仓库根目录运行，使用尚不存在的目标：

```powershell
python tools/package-skill.py --output dist/controller-board-codesign --archive dist/controller-board-codesign.zip
Copy-Item -LiteralPath dist/controller-board-codesign -Destination "$env:USERPROFILE/.codex/skills/controller-board-codesign" -Recurse
```

复制前检查目标不存在；已有安装应先检查差异再更新，避免覆盖用户修改。Skill 默认可被自动发现，也可明确用 `$controller-board-codesign` 调用；具体加载时机由宿主决定。

包包含 Skill、Python/JSON/JS 工具、文档、示例及目录引用的两份历史生成摘要。没有凭证、运行缓存、SDK、EDA 安装程序或完整历史大工程。`package-manifest.json` 对包内文件逐项记录 SHA256；`core_base_commit` 只代表源历史基点，未提交文件由实际哈希标识，不冒充旧提交内容。

Python 3.10+ 即可执行校验/选型/规划。真实生成另需已验证版本的 EDA 和可访问系统库。包不是模型、后台服务或 EDA 安装器。

## 从项目目录调用

```powershell
$skillRoot = "$env:USERPROFILE/.codex/skills/controller-board-codesign"
python "$skillRoot/scripts/run_tool.py" locate
python "$skillRoot/scripts/run_tool.py" --help
```

`locate` 返回实际资料/示例路径。将需求文件放在用户项目里，以新的输出目录调用 select、validate、plan 或 generate，参数与原工具一致。相对路径以当前项目目录为准，桥接不切换目录。

在对话中可说：

> 使用 $controller-board-codesign，先从我的需求整理已知和未知条件，比较合适型号；如果现有适配器不足，说明并完成所需研究或实现，再记录实际验证。

这段话是使用方式示例，不是已完成的端到端实测。宿主负责理解与执行，不要求用户手写 JSON。

## 名称迁移（2026-12-06）

项目统一为「主控板协同设计 Agent」，Skill 从 `esp32-codesign` 改为 `controller-board-codesign`，GitHub 仓库从 `esp32s3-codesign-agent` 改为 `controller-board-codesign-agent`。第一阶段工具仍支持 ESP32；改名不扩大实际通过验证的范围。

已有旧 Skill 安装应先保存自定义改动，再安装新包，并将旧目录移出技能目录，避免重复发现；本机旧安装备份至 `.codex/backups/skills/`。历史验证记录保留当时名称、路径和哈希，旧源码路径应在对应历史提交中查看。

## 验证层次

结构校验验证 Skill 命名/元数据；包测试验证运行代码、资料完整性、哈希、退出码和跨目录调用。它们不能证明选型推理、固件开发或自然语言到 EDA 行为正确。

下一阶段按独立通用需求保存原始输入、宿主/模型信息、生成的规格、工具动作与实际产物，验证完整行为链。固件、PCB、实板按实际执行分别记账。当前阶段报告见 [Skill 工作流验证](verification/2026-12-06-skill-workflow.md)。

## v0.2 工作流与规格（2026-12-06）

Skill 已明确已有硬件、只有产品目标和混合入口，并独立处理固件交付、源码参考和修改约定。工具同时接受 v0.1 与 v0.2；新详细规格的共享绑定独立于固件产物，旧输入不自动迁移。包版本更新为 0.2，宿主无需固定脚本或子 Agent 才能执行开放设计。

此阶段落实流程、数据表达和检查，未新增真实 EDA/固件/PCB/实板验收。见 [本阶段验证报告](verification/2026-12-06-workflow-options.md)；完整行为案例继续待执行。
