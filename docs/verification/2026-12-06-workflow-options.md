# 两类入口、混合输入与独立固件选项验证

日期：2026-12-06（北京时间）。基于交接版本 `b64b03e7b74ded8054bd1373a19c6950f6e6c8ee`，落实用户最新确认的工作流与规格。本阶段不执行新产品 EDA、固件构建或实板验收。

## 本阶段实现

- Skill 与宿主工作流区分已有硬件、只有产品目标、混合输入，先处理产品行为与整机硬件方案，再进入详细主控规格；保留锁定硬件，不将定位示例变成新项目。
- 保留仅硬件、适配已有固件、协同设计三种模式，分别记录固件交付、源码/接口参考及修改约定。
- 新增 JSON v0.2：workflow 记录入口、锁定器件和选项，interface_bindings 保存共享接口，firmware 仅记录需要交付固件时的框架依据。
- 硬件模式可以参考源码并导出共享符号；适配模式可以只交匹配硬件；无参考源码仍允许协同规格。
- 有参考但未约定修改权限时记录 unspecified 并只读使用。校验器仅保存声明，不自行读取/修改源码，也不赋予权限。
- 旧 v0.1 保持原有校验语义、契约结构与 CSV 列名，不静默迁移；v0.2 CSV 使用 interface_symbols。
- 当前范围内硬件规划保留 v0.2 工作流与接口契约；直接将协同总规格传给仅硬件生成器仍被拒绝。

## 实际检查

| 检查 | 命令/证据 | 结果 |
| --- | --- | --- |
| Python 单元、CLI、便携包回归 | `python -m unittest discover -s tests -v` | 76 项通过；原有 65 项 + 工作流 10 项 + 包集成 1 项 |
| JS 器件与运行时门禁 | `node --test tests/test_eda_library.cjs tests/test_runtime_match.cjs` | 13 项通过 |
| 源与安装 Skill 结构 | skill-creator/scripts/quick_validate.py；命令记录见 installed-smoke.json | 两处通过 |
| 安装前自定义改动检查 | 旧清单 60 项 SHA256 及额外文件检查 | 无改动或额外文件（忽略 Python 缓存） |
| 新包及安装文件 | 打包器先校验两份历史报告哈希；安装后核对清单 | 66 个清单文件一致，含清单共 67 文件 |
| 仓库外安装入口 | locate、help、四种 v0.2 组合 validate、v0.1 validate、原 N16R8 plan | 8 条命令通过；另有两项结构检查，共 10 条实际命令 |
| v0.2 输出断言 | installed-smoke.json 对应检查 | 共享符号、参考关系、forbidden、firmware=null 均保留，所有后续检查为 not_run |
| v0.1 输出断言 | 同上 | 契约版本 0.1 保留；N16R8 规划仍为 16384KiB Flash，固件 not_generated |
| Git diff 格式 | `git -c core.safecrlf=false diff --check` | 通过 |

新增工作流测试覆盖四种固件/参考组合、三类入口、只做匹配硬件的适配模式、权限未约定、结构错误、悬空/重复引用、模式矛盾、缺失固件决定、共享绑定缺失/错端点、旧版本隔离、规划门禁与实际 CLI 导出。全部使用合成声明或现有规划输入，不视为真实源码兼容性结论。

## 包与安装

本机安装：`C:/Users/Administrator/.codex/skills/controller-board-codesign`。

更新前完整备份：`C:/Users/Administrator/.codex/backups/skills/controller-board-codesign-2026-12-06-before-workflow-v02`。旧清单检查通过后复制备份并复核，再覆盖新包文件与清单；旧文件都包含在新包内，无需删除用户数据。

ZIP 位于本地忽略目录 `dist/controller-board-codesign-workflow-v0.2.zip`，SHA256：`5613cc6ce9e5cfbbc442f6b28cf3b7d2bce2337589d4ab51ec01f943c3683b87`。package_version=0.2，core_base_commit 为交接提交，source_worktree_modified=true；实际字节由包清单标识，不能把该基点误称为包含本阶段代码的提交。

包在本文与开发记录追加前构建，不包含本文；当前阶段源码和证据以本阶段提交为准。已安装 Skill 与上述 ZIP/清单一致，没有把新报告内容伪装成已安装的包内容。

原始安装/仓库外命令和摘要见 [证据目录](../../artifacts/workflow-options/2026-12-06/)。测试命令及退出码来自本次会话实际执行结果；未保存独立完整单测原始 stdout，不将摘要冒充原始日志。相关源文件哈希单独记录，历史证据不改写。

## 未执行与后续

自然语言完整宿主行为、真实源码提取与修改、EDA 连接/DRC/重开、固件源码交付与编译、产品 PCB、制造和实板均未在本阶段执行。旧工程通过状态没有继承到新规格。

锁定清单仅检查引用和入口一致性，跨版本是否违反用户锁定约定仍须宿主核对。源码参考暂为单个主参考 ID，多资料组合由来源描述关联；无自动源码分析、许可证检查或权限验证。

下一阶段先选择独立通用且明确范围的自然语言到 EDA 案例，保存实际输入、宿主/模型、规格、动作和新工程证据；再验证真实功能固件与构建。完整产品验收状态保持待执行。
