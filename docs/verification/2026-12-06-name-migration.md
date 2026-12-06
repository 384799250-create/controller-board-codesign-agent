# 主控板协同设计 Agent 名称迁移

2026-12-06，用户确认采用以下名称：

| 对象 | 新名称 |
| --- | --- |
| 项目 | 主控板协同设计 Agent |
| Skill | controller-board-codesign |
| GitHub 仓库 | 384799250-create/controller-board-codesign-agent |

长期目标为根据已有硬件与功能需求匹配主控方案、生成主控板及配套固件；第一阶段工具仍支持 ESP32，改名不表示其他平台已经适配或验证。

当前文档、入口、UI 元数据、打包器和包集成测试已更新。本地工作目录保留既有路径，避免打断当前工作与历史引用。旧开发记录、原始输出及哈希保持原样，旧 Skill 路径应在当时提交中查看。

## 本机安装

新安装：`C:/Users/Administrator/.codex/skills/controller-board-codesign`。

旧安装完整备份至 `C:/Users/Administrator/.codex/backups/skills/esp32-codesign-2026-12-06-before-rename`；旧清单核对未发现修改，旧目录已移出技能发现目录。没有删除旧文件或保留两个重复入口。

便携包：`dist/controller-board-codesign-v0.1.zip`，135227 字节，SHA256 `1b09217dbe1dd7c423bb6a1cc5640d33cf769b52be4d39000b2acda34aeb98ee`。含清单共 61 文件，清单中的 60 个文件在安装后逐项核对通过。包在本阶段提交前构建，以基点 2799670 加实际文件哈希标识，不冒充基点提交的原内容。

## 实际检查

`python -m unittest discover -s tests -p test_skill_package.py -v`：4 项通过，覆盖新目录和 ZIP 路径、包内历史证据哈希、仓库外调用、失败退出码与拒绝覆盖。未重复运行无改动的 EDA/电路单元测试。

源 Skill 与安装 Skill 均经官方 quick_validate 输出 `Skill is valid!`。在仓库外实际执行安装 Skill 的结构检查、locate、select 和 N16R8 plan，4 条命令均退出 0。规划仍记录 eda=not_run，主控 CAD 身份待运行时匹配。

本阶段未执行完整宿主行为链、EDA、固件构建和实板测试。原始命令与响应见 [commands.json](../../artifacts/name-migration/2026-12-06/commands.json)，清单与摘要位于同目录。

## 仓库改名

使用本机既有 GitHub 凭证通过 GitHub API 将原仓库原地改名，并更新简介及本地 origin。新旧仓库 ID 同为 1484746121；已读取新地址核实，因此没有新建仓库或迁移提交历史。核对记录见 [repository-rename.json](../../artifacts/name-migration/2026-12-06/repository-rename.json)。
