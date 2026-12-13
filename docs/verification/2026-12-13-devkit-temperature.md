# 成品板与嘉立创 EDA 温度扩展板｜0.15 实测

2026-12-13，Codex 桌面 / OpenAI GPT-6，未取得更细的模型快照标识。基线为 0.14 的 `2c6f3ccd994ba2973c9f8fe6c865eddcdccc3f11`。按[复评](2026-12-12-reassessment.md)扩大到第二类硬件组合。[任务原文](../../examples/behavior/devkit-temperature/request.md)是宿主自拟基准，不代表用户已购买、独立盲测或赛事验收。

**打开[当前 0x49 工程及复现命令](../../examples/behavior/devkit-temperature/README.md)**。硬件主交付是嘉立创 EDA 原生可编辑的温度扩展板，完整九文件工程，选择 Schematic1 → P1 和 PCB2。开发板另购。当前可审核，不能作为已放行生产文件。详见[证据索引](../../artifacts/behavior/2026-12-13-devkit-temperature/README.md)。

## 设计决定与外部参考

已有板是 ESP32-S3-DevKitC-1-N16R8 v1.1，WROOM-1-N16R8 模组，16 MiB Quad Flash 与 8 MiB Octal PSRAM。对照 [esp-dev-kits 固定版本](https://github.com/espressif/esp-dev-kits/tree/d9298299d2b666eea5f289dc397ee132b81fa8be/docs/en/esp32-s3-devkitc-1) 的订货表、用户指南，以及乐鑫 v1.1 原理图和机械图，核对板载 RGB 在 GPIO38、GPIO35～37 已占用、供电方式及 J1 排针。未从关键词查询确认成品板的准确 C 号，不以模组 C 号替代。只参考公开资料，未移植开发框架、跨格式重建主工程或分发现成板设计。13 份来源的版本、页码和摘要在 [sources.json](../../artifacts/behavior/2026-12-13-devkit-temperature/sources.json)。

USB 转串口单独供电。为降低主控热源影响，探头独立安装，100 mm 四线，不直接叠插。开发板 J1.1、12、15、22 依次接小板 J1.1～4（3V3、GPIO8 SDA、GPIO9 SCL、GND）。扩展板 5 件、4 组：U1 NXP LM75BD,118 / C34565，R1/R2 0603WAF4701T5E / C23162，C1 CC0603KRX7R9BB104 / C14663，J1 PZ254V-11-04P / C492403。成品板、线束与探头物料分开。

根据 UM10204 Rev. 7、SLVA689A 和器件条件，100 kHz 开漏，内部上拉关闭，4.7 kΩ ±1% 各一颗，假定每线 150 pF、板端 3.2～3.4 V。按 0.8473 × 4747 Ω × 150 pF 算 30%～70% 上升时间 603.32 ns；两线都拉低加传感器耗流预算 1.761423 mA，小于分配的 3 mA。它们是限定假设下的估算，未测 LDO 余量、边沿、时序或瞬态。LM75B 分辨率为 0.125 °C，−25～100 °C 规格 ±2 °C，全范围 −55～125 °C 为 ±3 °C；不能推为整机额定范围。

## 真实工程操作

嘉立创 EDA 专业版 4.1.126.e878aa07，HALF_OFFLINE，使用真实系统库和 CLI。以下次数来自对应调用记录，前后工程各自存档。

| 步骤 | 实际结果 |
| --- | --- |
| 100 mm 原理图 | 46 次调用。器件身份、17 个连接端点、4 网、8 处装配说明、网表/BOM 与重开通过。原理图 DRC 无项目，格式 0 错误、1 警告、1 信息 |
| 75 mm 仅硬件变体 | 另 46 次。修复线长说明固定为 100 mm，按实际设计重新生成和重开。只读参考 lm75b.c，修改许可 unspecified；未生成固件 |
| 首次布局试验 | DRC 通过，但装配图上 C1 和 U1 外框过近，C1 后来左移 40 mil。顶层 OVAL 焊盘的 ROUND 零直径孔与回读 null 不同，只认受限的零值组合。保留 draft 失败 |
| 正式初版 0x48 | 19 次。PCB 配置最初 5 处 SCHEMA_REQUIRED，只补未指定的 preferenceConfig 及四处 display。保留 editor-project、修复明细和重开版。未放宽规则 |
| 正式改版 0x49 | 28 次，3 个会话关闭，原件哈希保持。A0 从 GND 改到 VDD33，同步文字。ECO 后 5 项 DRC，拆除 1 段、增加 1 段、重铺后 0 项，重开仍为 0。九文件中仅工程清单、P1 和 PCB2 改变 |
| 独立重建和再改版 | board03 因反向保存四条线段被误拒，保留失败。仅归一化无方向线段首尾，数量、层、宽度、网络与坐标仍受检。board04 独立建板 19 次，再在其副本改版 28 次，同样从 5 项降至 0 项。两版各保留 27 段、七条未变说明和 J1 锁 |

两条 PCB 文档身份分别是 `db4572c840d5a419`、`c4b1ad11aa0bf6ef`。两次改版均把 U1.7 自 (475,611.5) 至 (525,611.5) 的顶层 10 mil 铜线换成至 (425,611.5) 的线，坐标为 mil。初次改版报告仍是当时的 9 项重验动作，现行 14 项在 [current-change.json](../../artifacts/behavior/2026-12-13-devkit-temperature/checks/current-change.json) 和第二次改版中独立核对。历史报告中 firmware=rebuild_required、simulation=not_run 反映当时状态。

## PCB、工艺与制造

[本版几何检查](../../artifacts/behavior/2026-12-13-devkit-temperature/revision/pcb-check/pcb-test-report.json)覆盖 22.86 × 21.59 mm 两层板、5 件、18 焊盘（17 个带网，U1.3 OS 单独隔离）、4 网、28 段、7 过孔、11 PTH。重算 initial、revision、board03、board04、revision02 五份 CAM，复现板与各自对应版本的 8 图层几何差异均为 0、11 孔相同。仅允许板框文件中未被选用的有效孔径定义变化。飞针 JSON 的 22 条记录对应 18 个独立焊盘，J1 各出现两次；IPC-D-356A 对应 18 焊盘、7 过孔。检查导出文件不代表已做飞针实测。

[两版差异](../../artifacts/behavior/2026-12-13-devkit-temperature/manufacturing/cam-delta.json)只在顶层铜，面积 0.489179597 mm²。BOM、坐标字节相同。14 个钢网开口，R1/R2 四处合计超出阻焊 0.126016 mm²、超出铜 0.333452 mm²，最小丝印到阻焊距离约 0.052195 mm。已发现并列为待审，不能将重现该几何当成工艺合格。单板提案 `13939c23d8312ae1bcc5daf4ff6f6f66b8c07d60318ee97e543f69bdf1053735` 仍有 [9 项阻断](../../artifacts/behavior/2026-12-13-devkit-temperature/manufacturing/review/production-report.md)。4 SMD、1 THT；在线供应、钢网、孔、拼板与方向待核。未送审、未付款、未烧录。

## 固件及配套仿真

原创驱动和 ESP-IDF 5.4 目标程序，PlatformIO espressif32 6.10.0。两版各生成 209248 字节应用。SDK QIO 80 MHz，启动镜像 DIO 16 MB 80 MHz，启用 Octal PSRAM，UART0 115200。核对 SDK、构建输入、8 份编译输出、ELF 的 i2c_profile 符号与应用段、分区及合并镜像；互换固件或 ELF 被拒绝。

| 实际构建 | 接口表：SDA / SCL / 7 位地址 / Hz | 合并镜像 SHA256 |
| --- | --- | --- |
| app48 | 8 / 9 / 72 / 100000 | `23220b43106435e4d882c7977c33460cb133826480450fd366a37131049c976c` |
| app49（交付） | 8 / 9 / 73 / 100000 | `496becfb046fdd54d0c6a28a743ec6e62e00853fc7fcdcbf78692dbd5a03c1f0` |
| expansion-build 独立重建 | 8 / 9 / 73 / 100000 | `12da0ec592569b44be21517ea1a3c3a605ed2ca5c4026bb70367a57b1d6b3021` |

前两版符号地址为 0x3c025878，独立构建为 0x3c025834、应用 209168 字节。各次以本次运行证据为准，不保证可重复到相同字节。仅对案例确认的 1 Hz 行为生成该程序；上电等待 250 ms，丢弃首读，失联、超时、配置异常或越界时不沿用旧值，恢复先重新丢弃一次。未将程序烧到实物。

[项目内 LM75B 模型](../../examples/behavior/devkit-temperature/model/contract.md)参考 NXP Rev 6.1 的配置与温度读路径，按 100 ms 周期更新（10 ms 典型转换时间与更新周期不同）。GCC 遍历 65,536 帧；WASI SDK 25 实际编译芯片与两版驱动探针，Node 对模型执行 2,048 次地址探测和 8 组温度向量；[四种配对](../../artifacts/behavior/2026-12-13-devkit-temperature/checks/pair.json)中，同址能读 23.625、−10.125 °C 等，异址返回 IO 并清零。测试桥只模拟事务和 Chips API，不执行 ESP-IDF 控制器或 Wokwi。OS、阈值、模拟转换精度和热响应未覆盖。

[验收包](../../examples/behavior/devkit-temperature/ready/acceptance.md)包含 58 项绑定资源，指纹 `a9804317191fdf682d3dbc687e936586f68dc896b5232025124fc15a6c520f05`。Wokwi CLI 0.29.1 官方离线 lint 通过，1 条未文档化 S3 载体提示。先前在未保存网页导入早期图与芯片，临时文件控件失效，后续浏览器操作未获许可，详见[原始说明](../../artifacts/behavior/2026-12-13-devkit-temperature/checks/web-attempt.md)。最终接线图只做离线检查，没有确认固件加载成功。未公开发布、未提交社区模型。Agent 仿真 not_run、用户 pending、C1 待单独物理验证。

## 可视工作流与仓库外验证

本机 Chrome 实测横向工作流，1536×950 适应画布为 65%。v2 显示旧版 0x48 的固件证据已过期，只读，Esc 收起；切回 v12 清除历史提示。390×844 预览机械修改需复核 PCB、自测、用户、制造、实板与交付，不让独立固件构建失效。仅预览，未保存变更。v12 的 PCB 和构建已完成，Agent 自测受阻，用户、实板待验，制造和交付受阻。

[画布](../../artifacts/behavior/2026-12-13-devkit-temperature/web/flow-fit.png) · [历史只读](../../artifacts/behavior/2026-12-13-devkit-temperature/web/flow-history.png) · [手机端变更预览](../../artifacts/behavior/2026-12-13-devkit-temperature/web/mobile-pcb.png)（三张截图在完整仓库）。

完整归档 310 份，便携子集 240 份，均不含清单自身。Python 3.12.10 / Shapely 2.1.2 / Pillow 12.3.0 / Node 24.20.0。隔离环境没有 Pillow 时曾在输出 PNG 失败，现离线复核输出 SVG 即可；生成带测试台的 PCB 前检查 Shapely 和 Pillow。重新输出的 PNG 及 JSON 与归档逐字节相同。无需在线服务即可复核，不能把重放当成新执行或新批准。
