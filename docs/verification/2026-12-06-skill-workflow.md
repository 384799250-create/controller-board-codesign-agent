# Skill 入口、便携打包与工作流验证

日期：2026-12-06。用户将产品定位为 Skill 或 Skill + 工作流，部分开放任务由宿主 Agent 执行，不要求全部预先程序化。

## 本阶段交付

- `skills/esp32-codesign/`：入口、UI 元数据、宿主工作流、工具边界与调用脚本。默认允许自动发现，也可显式调用。
- `tools/package-skill.py`：构建自带 Python/JSON/JS 工具的目录和可选 ZIP，复制明确范围的文档/示例，检查并保留两份历史报告原字节，生成逐文件 SHA256 清单。
- 重写架构与首版范围，说明 Skill、宿主、共享契约与工具的职责。超出既有适配器的需求可转为宿主研究、设计和实现任务，不能删减实际需求绕过门禁。
- 安装到 `C:/Users/Administrator/.codex/skills/esp32-codesign`。原位置不存在，本次创建新安装，没有覆盖已有技能或改变模型配置。

Skill 本身不是模型、后台调度服务或 EDA 安装器。宿主依当前授权执行任务；子 Agent 不是必需依赖。

## 实际验证

| 检查 | 结果 |
| --- | --- |
| 源 Skill 与安装 Skill 的官方 quick_validate | 两处均输出 Skill is valid! |
| Python 单元与 CLI/包集成检查 | 65 项通过（原有 61 + 新增 4） |
| JS 器件/运行时门禁回归 | 13 项通过 |
| ZIP 与目录文件哈希、历史报告字节 | 通过；安装包清单 59 项均核对一致，含清单共 60 文件 |
| 仓库外的已安装桥接入口 | locate/select/validate/plan/缺参/拒绝覆盖，共 6 条实际命令符合预期 |
| 真实 EDA、固件编译与实板 | 本阶段未执行；已有历史结果没有继承给新项目 |
| 独立自然语言到完整设计行为验收 | 未执行；Skill 指令与工具检查不替代此项 |

运行命令：

```text
python -m unittest discover -s tests -v
node --test tests/test_eda_library.cjs tests/test_runtime_match.cjs
python <skill-creator>/scripts/quick_validate.py skills/esp32-codesign
python tools/package-skill.py --output dist/esp32-codesign-v0.1 --archive dist/esp32-codesign-v0.1.zip
python <skill-creator>/scripts/quick_validate.py C:/Users/Administrator/.codex/skills/esp32-codesign
```

运行环境 Python 3.12.10，Windows。跨目录命令的原始参数、退出码、stdout/stderr 保存于 [commands.json](../../artifacts/skill-workflow/2026-12-06/commands.json)；输入和输出副本位于同目录 smoke/。规划保留 N16R8、16384KiB Flash 和 U1 待匹配状态；未启动 EDA。缺参退出 1 且无契约，拒绝覆盖退出 2；历史报告可以通过哈希读取，但新项目检查仍为 not_run。

新包测试还验证了含空格路径、调用项目中同名模块不会遮蔽自带 runtime，以及历史报告在 ZIP 内字节一致。首次测试在 Windows 临时目录的短路径/长路径比较上失败，规范化测试路径后通过；这是测试路径断言修正，不修改产品检查结果。

## 包身份与限制

已安装 ZIP 大小 130869 字节，SHA256：`e7398aa8176e64e6e3fde7427d9d3f8c306f831b081bd73109cf3f19ca7719ea`。

该包在本阶段提交之前构建，清单 `core_base_commit=0290f593119d3160d384c7bf35f2e576fa153ce9`、`source_worktree_modified=true`，明确表示基点之外还有本阶段内容。实际分发字节以 [package-manifest.json](../../artifacts/skill-workflow/2026-12-06/package-manifest.json) 为准；不能把基点提交误称为完整 Skill 版本。ZIP 位于本地 dist/（忽略目录），仓库保留源代码、打包器及清单，后续可重新打包。

包内历史资料仅包含目录引用的生成摘要和技术验证文档，完整工程/日志在仓库。包在本报告写成前构建，不包含本报告。安装后的新 Skill 是否在当前会话即时被加载取决于宿主，本阶段只验证文件安装和直接脚本调用，没有声称已验证自动发现行为。

下一阶段应使用独立通用需求，保存原始自然语言输入、实际宿主/模型信息、生成的规格、真实工具动作和产物，完成行为验收，再扩展固件与实际构建。
