# ESP32 模组选型验证

日期：2026-12-06；基线提交 `015d8a6`。本阶段只实现 ESP32，STM32 按用户最新要求留到后续。

## 已实现

新增 `select` 命令、独立选型需求、官方资料目录及 `plan/generate --selection` 门禁。比较经典 ESP32、ESP32-C3、ESP32-S3 的 34 个准确模组型号，分别记录推荐依据、排除原因、缺参和并列取舍。选型支持不作为原理图生成支持的替代。

官方资料：经典 WROOM-32E/32UE v2.1；C3 WROOM-02/02U v1.7；S3 WROOM-1/1U v1.8。实际下载并提取比较表、功能、引脚和绑带说明；核对比较表及备注页的渲染图。每个目录型号的完整订货字符串均存在于官方摘录中，测试会检查。目录保存 PDF URL、版本、获取日期、页码与 SHA256；未提交本地 PDF 依赖环境或 STM32 数据。

## 执行结果

| 输入 | 实际结果 |
| --- | --- |
| 小容量 Wi-Fi 控制需求 | 推荐 ESP32-C3-WROOM-02-N4 |
| 8MiB Flash、8MiB PSRAM、双核、PCB 天线 | 推荐 ESP32-S3-WROOM-1-N8R8 |
| Bluetooth Classic | 推荐 ESP32-WROOM-32E-N4；C3/S3 被排除 |
| 8MiB PSRAM、外接天线 | 推荐 ESP32-S3-WROOM-1U-N8R8 |
| PSRAM 需求 unknown | blocked，保留具体确认问题，无推荐 |
| 默认 R8 配置、环境上限 85°C | no_match，保留温度原因，不自动启用 ECC |
| S3、至少 2MiB PSRAM、GPIO35 输出 | 推荐 N8R2，排除占用 GPIO35 的 R8 |
| 指定 S3 但要求传统蓝牙 | no_match，不自动更换指定型号 |
| PCB/外接天线均可且两型号并列 | needs_choice，不按名字排序决定 |
| 完整有效的限定候选报价 | 按声明单价选择 S3-N4，而不是容量更小的 C3 |
| 一个技术可行候选缺报价 | blocked，不声称另一个就是最便宜 |

11 个案例按明确日期 2026-12-06 实际回放并全部符合预期。价格示例的 purpose/source 为 test_fixture，价格和库存均为合成值，不代表真实市场；正常 CLI 按当前北京时间判断报价有效性。

46 项 Python 测试、4 项 JS 测试通过。新增覆盖包括官方型号摘录、资料差异、PSRAM/输入专用/绑带/USB 引脚、指定型号锁定、供电/温度/尺寸、并列、过期/未来/数量不符/缺失报价、预算/库存、不完整或异常输入、生成支持阻断及 CLI 输出不覆盖。

## 实际 EDA 验证

执行：

```powershell
python -m codesign_agent generate examples/hardware/s3_gpio_breakout.json --selection examples/selection/s3_memory.json --cli D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --output artifacts/selection/2026-12-06/selected-eda
```

选型得到 N8R8，经型号、GPIO、供电及原有配方门禁后执行真实 CLI。9 器件、8 网络完整端点比对通过；严格原理图 DRC 明细为空、门禁 true；关闭重开后的器件身份/数量、连接和 DRC 通过。格式检查仍为 0 error、1 warning（缺省 CANVAS）、1 info（单文件无法核验跨文档引用），原样保留。

本机大陆版嘉立创 EDA 安装于 `D:/Embedded/software/LCEDA-Pro`；客户端与桥接 `4.1.126.e878aa07`，运行模式 HALF_OFFLINE，doctor connected/versionMatch 均为 true。使用 Source API，分别等待落盘、图页就绪和画布一致。两个本阶段隐藏会话均已关闭，结束清单无活动 CLI 会话。

另实际运行 `select --design-spec`：N8R8 可交接并输出 selected-spec.json；C3 推荐正确但交接报 GENERATION_NOT_ADAPTED，不输出设计；未知 PSRAM 不输出设计。`plan --selection` 保留完整选型结果。原有明确型号入口仍可用。

本次 EDA 检查属于原理图适配器集成验证，不是完整模型 Agent 验收。PCB、固件生成/编译、实板、应用可用内存、外设并发、软件迁移、天线布局和市场报价没有验证。

## 范围与过程记录

- 用户最初提出后续覆盖 ESP32/STM32，随后明确当前先做 ESP32。本阶段仓库仅新增 ESP32 目录和规则，没有 STM32 推荐或生成支持。
- 第一次 PDF 文本打印受 Windows GBK 输出编码影响，改用 UTF-8 后继续读取；资料文件未受影响。
- 一次 CLI 证据采集按 UTF-8 解码 GBK 问题文本导致替换字符；原捕获保留在本地，使用明确 UTF-8 的独立新输出重跑，归档正确的实际问题文本。
- 推荐是已声明约束下、当前已核实目录中的选择；不能把“最小内存余量”称为最低成本或最佳跨架构性能。
- 当前输入仍为 JSON；自然语言理解与模型编排待实现。GPIO 是明确指定脚的限制检查，没有自动完成所有外设引脚分配。

[证据目录](../../artifacts/selection/2026-12-06/README.md)保存实际报告、执行命令、测试、资料摘录、选型后生成的工程副本/BOM/网表/PNG、会话状态及内容摘要。
