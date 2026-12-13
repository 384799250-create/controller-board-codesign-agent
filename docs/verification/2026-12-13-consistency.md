# 0.13｜接口、目标板与改版验收一致性

2026-12-13，北京时间。基线 [2a580b6](https://github.com/384799250-create/controller-board-codesign-agent/tree/2a580b6db188b468a1410865e24c2e8db309ab5a)，复评后在原仓库开发。宿主 Codex 桌面 / OpenAI GPT-6，未提供更细快照。以嘉立创比赛所需的原生可编辑工程与制造链为主，Wokwi 只承担其中的数字交互验证。未声明报名或审核通过。

## 用同一份需求再跑嘉立创

[本轮独立工程、原生 BOM、网表和重开响应](../../artifacts/behavior/2026-12-13-consistency/n8r2)与[初始失败图面](../../artifacts/behavior/2026-12-12-reassessment/n8r2/exports/schematic.png)分别保留。原需求是双通道测量输出，J2.2 → GPIO7，J2.4 → GPIO5，J2.1/3 未连接。用同一 N8R2 输入重新建工程，不是增量修改旧图。在嘉立创 EDA 专业版 4.1.126.e878aa07、HALF_OFFLINE 下实际执行 47 次 CLI 调用。系统库查得 ESP32-S3-WROOM-1-N8R2 / C2913204，核对 11 器件、6 组 BOM、8 网络；原理图严格 DRC、文件落盘与重开通过。格式 0 error、1 warning（默认 CANVAS）、1 info（跨文件引用）。不包含此款板的 PCB 或固件验证。

解压或保留完整 project 目录，打开 Codesign-review_two-905133be6b.eprj3，选择 Schematic1 → P1；模板 PCB1 不是已布局板。图面标注为 **J2: 1=NC / 2=IO7 / 3=NC / 4=IO5**；已核对实际 P1.esch2 和导出图。P1.esch2 SHA256 为 `251388af1190c27b185d7baa98211b82fde46400455eb8b367e489914c70e46a`。run.json 是去本机路径的摘要，含原始 CLI 命令和响应哈希；复用原始需求、选型和接口表，变更的是新建工程和真实导出。

## 重放旧反例

入口为 `python -X utf8 tools/recheck-20261212.py --probe`。先核对两次各 20 份归档，再在临时副本运行；[实际观测](../../artifacts/behavior/2026-12-13-consistency/probes.json)。退出 0 代表重放完成。

| 反例 | 0.13 观测 |
| --- | --- |
| 将 TX 改为 GPIO17 | 规划和固件同步均拒绝，原头文件仍为 43。RX 错误、缺事实、布尔/浮点、别名、第三端、物料或 SDK 错误另有测试 |
| 锁定排针不换型号但交换触点 | changes 拦截并列出外部触点差异。单独规划没有前版，不能判断变化，改版必须给 --baseline |
| 内部换脚 | 原 N16R8 通道 1、3 交换而外部针序不变，可继续。复核历史两个网、重开、接口表、头文件、SDK 和构建产物；未宣称本轮重新构建 |
| 撤回 PCB 或变更尺寸 | 相关自测、用户、制造放行和交付过期；旧版本可查，固件字节不动。仅接口测试有独立范围 |
| 完成后修改固件 | 临时软件夹具由版本 1 正常保存到 2。未改变真实项目的用户、厂方或实板状态 |
| 参考许可与范围 | 未指定权限按只读；有参考却写不适用、已完成设计与工作流不符、空成品板清单均拒绝 |
| 删除手动、超时或目标板核对 | 测试台拒绝缺项。用户反馈需匹配当前运行及原始证据，不能复用开发板演示 |

真实 N8R8 [原生 PCB 与 CAM 重算](../../artifacts/behavior/2026-12-13-consistency/pcb-test-report.json)：13 器件、79 焊盘、189 线段、58 过孔，10 网、50 接触点、70 孔；使用最终回读，不重新声称本轮执行 PCB DRC。[仿真报告](../../artifacts/behavior/2026-12-13-consistency/simulation-report.json)复核已归档的运行，未另跑 Wokwi。Agent passed，用户 pending；C1～C3 的瞬态与实测未完成。[制造审核](../../artifacts/behavior/2026-12-13-consistency/production-report.json)沿用 review-current.json，仍有 9 项阻断。未投产、未烧录、未联系供应商。

网页实测：1440×1000 桌面适应画布为 60%；目标板检查排在 Agent 自测之前。在工作副本切换直接集成，预览和保存版本 2，PCB/制造单列不适用，实板仍需验证。390×844 查看历史，页面可用宽/内容宽均为 375，面板边界为 8~367，旧版保存禁用。该交互测试输入的开发板名称只为检验表单，未经选型，不作为订货依据。

首次 257 项 Python 回归有 4 个失败及 1 个错误，均来自 v0.1 报告缺 v0.2 新端点字段，[保留摘要](../../artifacts/behavior/2026-12-13-consistency/first-regression.txt)。按旧版字段严格比较并独立保留现有门禁，重跑 257 项通过；13 项 Node、Skill 结构检查和六个规格预期通过。Python 3.12.10 / Node 24.20.0 / Shapely 2.1.2，CAM 有 resolution 弃用提示。

## 开源实现取舍

按固定提交读取，核对 32 份文件的 Git blob 与 SHA256，[逐文件清单](../../artifacts/behavior/2026-12-13-consistency/source-review.json)。本阶段采用接口建模与验证方法，自行实现；没有将这些仓库代码复制或作为运行时依赖。更多资料与后续实际分发须另查对应许可。

| 项目 / 固定提交 | 根许可或范围 | 采用与边界 |
| --- | --- | --- |
| [atopile/atopile @ 619eda7f](https://github.com/atopile/atopile/tree/619eda7f777558a3e500dbad9cc2941712881495) | MIT | 参考 UART_Base.py 的 TX/RX/baud 共同约束及 I2C.py 的上拉与频率建模。未引入编译器或 DSL。 |
| [tscircuit/tscircuit @ d8ebd0bd](https://github.com/tscircuit/tscircuit/tree/d8ebd0bde4b2c068ae37e55b24ddc13616368b06) | MIT | index.ts 主要再导出 core，进一步核对实际实现。 |
| [tscircuit/core @ 78e95866](https://github.com/tscircuit/core/tree/78e95866a6209b8734617783403873c69158496b) | MIT | 参考 Port.ts 的多视图身份、assertUnambiguousPhysicalPortSelection.ts 的物理映射排歧。 |
| [easyeda/easyeda-cli-skill @ 0bbcd31e](https://github.com/easyeda/easyeda-cli-skill/tree/0bbcd31e0903db6b4ca2db35129d8a68fea27bb0) | Apache-2.0 | 对照 doctor、会话与 CLI 检测；沿用原仓库执行入口。 |
| [easyeda/easyeda-format-skill @ dd668f5b](https://github.com/easyeda/easyeda-format-skill/tree/dd668f5ba5148365c89df0b45d5afc5e60ce8404) | MIT | 对照 PCB/pad_net.md 和 SCH_PAGE/pin.md，独立保留物理脚编号、名称及网络。 |
| [easyeda/easyeda-api-skill @ ea284cae](https://github.com/easyeda/easyeda-api-skill/tree/ea284cae493470591cff6fa8b4887b3f14cc8d76) | 未见明确根许可 | 只查 SCH_SourcePrimitiveComponent、SCH_SourceNetlist、SCH_SourcePin 与 DMT_Schematic 文档，不纳入代码。 |
| [espressif/esp-dev-kits @ d9298299](https://github.com/espressif/esp-dev-kits/tree/d9298299d2b666eea5f289dc397ee132b81fa8be) | 代码 Apache-2.0 / 文档 CC BY-SA 4.0 | 参考 Espressif Systems 两版 DevKitC-1 使用指南，区分板卡修订、模组型号及资源；暂不据此宣布已验证该开发板。 |
