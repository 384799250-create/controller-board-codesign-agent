# 规格到真实原理图的验证记录

日期：2026-12-06。基线提交 `912545b`；本阶段新增文件的精确内容由证据目录的 SHA256 清单及本报告所属提交固定。

## 实际结果

已打通结构化规格 → 受支持器件/引脚规划 → 嘉立创 EDA Source API → 可编辑原理图 → 网表连接比对 → DRC → 文件格式检查 → 保存关闭重开 → 再次回读的路径。实现范围为外接电源的 ESP32-S3 GPIO 接口原型，未接入模型、固件或 PCB。

| 检查 | GPIO4/5 基线 | GPIO6/5 变更 |
| --- | --- | --- |
| 来源/结构/规格门禁 | 通过 | 通过 |
| 固定库、器件、符号、封装与引脚身份 | 通过 | 通过 |
| 实际器件数量 | 9 | 9 |
| 全部 8 条网络及完整端点集合 | 与规划一致 | 与规划一致 |
| OUT_A 实际端点 | U1.4 ↔ J2.1 | U1.6 ↔ J2.1 |
| 其他网络 | 基线 | 与基线一致 |
| 严格原理图 DRC | 明细为空、门禁 true | 明细为空、门禁 true |
| 严格文件格式 | 0 error / 1 warning / 1 info | 0 error / 1 warning / 1 info |
| 关闭并重开 | 全网、器件身份/数量和 DRC 通过 | 全网、器件身份/数量和 DRC 通过 |
| 会话清理 | 通过 | 通过 |
| PCB / 固件编译 / 实板 | 未执行 | 未执行 |

变更演示为根据新输入创建独立新工程，证明实际连接受规格驱动；不证明原工程增量更新、手动改动保留或软硬件同步已经实现。

## 环境与证据

- 检测到大陆版嘉立创 EDA 专业版，安装在 `D:/Embedded/software/LCEDA-Pro`，可执行文件 `lceda-pro.exe`，客户端和桥接均为 `4.1.126.e878aa07`；运行时 API 为 `4.1.126`。
- `doctor`：`connected=true`、`versionMatch=true`，本次端点 `JLCEDAProd96dc040`；运行模式 `HALF_OFFLINE`，未修改用户模式。
- 按本机 `doc api` 确认接口后使用 Source API；读取磁盘前等待 `waitForPersistReady`，读取网表/DRC 前等待 `waitForAllDocsConsistent`，打开图页等待 `waitForDocumentReady`。
- [最终运行目录](../../artifacts/schematic-generation/2026-12-06/README.md)包含两个输入快照、规划、工程完整副本、BOM/网表/PNG、逐项报告、真实命令与原始响应。
- 29 项 Python 测试和 4 项 JS 测试通过，覆盖共享规格、GPIO 物理别名/PSRAM/保留脚、错误型号、供电/负载、未支持约束、遗漏引脚、网络别名、模式、阻止错误输入启动 EDA、失败清理与库身份改变阻断。
- 导出图片已目视检查：修正了底部器件与标题栏的重叠，添加接口用途/模块型号说明；C2 库默认隐藏值，显式显示 Name 属性后可见实际 `100nF`，未修改其电气参数。

实际执行命令：

```powershell
python -m codesign_agent generate examples/hardware/s3_gpio_breakout.json --cli D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --output artifacts/schematic-generation/2026-12-06/final-gpio4
python -m codesign_agent generate examples/hardware/s3_gpio_changed.json --cli D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --output artifacts/schematic-generation/2026-12-06/final-gpio6
python -m unittest discover -s tests -v
node --test tests/test_eda_library.cjs
```

## 真实失败与处理

1. 冷启动时一度等待超时；后续独立隐藏会话就绪后继续，未重放状态不明的创建操作。
2. 批量库搜索返回 `unexpected batch-search response shape: "result.lists" is not an array`，改用已有 `search` 做只读发现，再按真实身份核实。
3. 初次按 C492403 获取记录时得到 `PZ254V-11-04P_C492403`，后续查询却得到 `HDR-M_2.54_1x4P`。进一步比较发现它们不只是名称不同：器件 UUID 分别为 `a8ab...` 与 `d5e8...`。因此固定真实型号的库/器件 UUID，用 `LIB_Device.get` 精确读取，并保留型号、厂家型号、C 编号、符号/封装及全引脚核对；没有将通用记录当作等价替代。
4. Source 放置默认用查询名覆盖显示 Name，C2 出现 `ATTRMATCHCODE` warning。恢复库业务属性及 `Name = ={Value}` 后 DRC 通过。尝试把 U1 Name 改成型号也触发同规则，已撤回；型号说明改用独立文本，不改库属性或屏蔽规则。
5. 第一轮新增测试把数字预算当成文本成本约束，在共享规格门禁先被拒绝。修正测试输入为文本事实，验证了真正的配方约束阻断。

`failures/` 保留关键失败的原始响应、当时执行脚本和报告。早期失败报告中的 `not_run` 是旧版粗粒度状态，并不代表生成命令未调用；应以原始响应为准。最终代码在已尝试但未完整核验时记录 `not_verified`。

## 保留的诊断与边界

格式 warning 为 `COMPANION_MISSING`：Source 新建的 SCH_PAGE 缺 CANVAS，编辑器采用缺省画布配置；info 为 `REF_UNVERIFIABLE`：单文件无法校验另一文档的 schematic 引用。这两项原样记录，和零违规的原理图 DRC 分开。

乐鑫模组数据手册 v1.8，第 11–12 页核对全引脚及 Octal PSRAM 限制，第 41 页核对 EN RC；硬件设计指南核对至少 500mA 外部供电和至少 10uF 输入电容。资料 URL、获取日期和 PDF SHA256 写入版本化器件目录；相关真实库快照另存 `sources/`。

当前白名单只含 GPIO4/5/6/7。没有验证外部负载、上电默认态、逻辑门限、实际电流、噪声、射频或复位时序；没有稳压器、USB/ESD/自动下载电路。工程自带空白模板 PCB 不计作产品 PCB。所有结果均不构成制造或实板可运行保证，也不作为完整 Agent 的三个正式端到端案例。

机器猫没有参与本阶段的器件选择、结构设计或输入案例。
