# 运行时匹配与系列电路复用验证

日期：2026-12-06；基线提交 `946c308`。

## 结果

已实现确定型号后，运行时查找主控模组、核对器件/符号/封装，再用一份系列规则生成原理图。N16R8 的 C 编号/器件 UUID 未作为预先绑定写入生成代码或系列规则；其真实库身份来自实际查询。基础阻容和排针仍使用固定已验证器件。

| 运行 | 实际主控 | 匹配来源 | 缓存处理 | 工程复验 |
| --- | --- | --- | --- | --- |
| n16-cold | ESP32-S3-WROOM-1-N16R8 / C2913202 | 实时搜索 | 无缓存；完成后保存 | 通过 |
| n16-warm | ESP32-S3-WROOM-1-N16R8 / C2913202 | 缓存定位＋实时复核 | 实时读身份/符号/封装；完成后更新 | 通过 |
| n8-regression | ESP32-S3-WROOM-1-N8R8 / C2913201 | 实时搜索 | 独立型号键；完成后保存 | 通过 |

每个工程均为 9 器件、8 网络，全部端点集合与规划一致。严格原理图 DRC 明细为空、布尔门禁 true；严格格式检查 0 error、1 warning（客户端生成的 SCH_PAGE 缺省 CANVAS）、1 info（跨文档引用无法单文件确认）。关闭重开后再次核对数量、真实料号/厂家型号、全部连接和 DRC。N16 冷/热缓存的实际连接一致，BOM 中 U1 均为 N16R8。

N16R8 的 module-configuration.json 正确记录 16384KiB Flash、8192KiB Octal PSRAM；N8R8 为 8192KiB/8192KiB。固件状态均为 not_generated，没有写入 SDK 配置或执行编译。

## 工具与步骤

检测大陆版嘉立创 EDA，安装路径 `D:/Embedded/software/LCEDA-Pro`，可执行文件 lceda-pro.exe，客户端/桥接 `4.1.126.e878aa07`、运行时 API `4.1.126`。doctor connected/versionMatch 均为 true，端点 JLCEDAProd96dc040；运行模式 HALF_OFFLINE，未改变用户模式。

先读取本机 doc api，使用 LIB_Device.searchByProperties/search/get、LIB_Symbol.getGeometry、LIB_Footprint.getGeometry 做只读预检。匹配成功前不创建工程。随后使用原理图 Source API，分别等待落盘、图页就绪、画布一致，再读网表/DRC和导出。

最终归档的三组执行命令：

```powershell
python -m codesign_agent generate examples/hardware/s3_n16r8_gpio.json --selection examples/selection/s3_memory.json --choose-model ESP32-S3-WROOM-1-N16R8 --cli D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --cache-dir work/runtime-cache-final --output artifacts/runtime-matching/2026-12-06/n16-cold
python -m codesign_agent generate examples/hardware/s3_n16r8_gpio.json --selection examples/selection/s3_memory.json --choose-model ESP32-S3-WROOM-1-N16R8 --cli D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --cache-dir work/runtime-cache-final --output artifacts/runtime-matching/2026-12-06/n16-warm
python -m codesign_agent generate examples/hardware/s3_gpio_breakout.json --selection examples/selection/s3_memory.json --choose-model ESP32-S3-WROOM-1-N8R8 --cli D:/Embedded/software/LCEDA-Pro/lceda-pro.exe --cache-dir work/runtime-cache-final --output artifacts/runtime-matching/2026-12-06/n8-regression
```

完成后关闭本阶段创建的全部会话，结束清单中所有会话均为 closed。导出 PNG 已目视检查，模块型号说明与连线随实际符号变化，元件与标题栏没有重叠。

## 真实发现与门禁

- N16R8 的属性精确搜索返回空数组；关键词搜索得到真实系统库候选，读取详情并按厂家型号、厂家、来源库、供应商、C 编号、全引脚和封装几何严格核对后接受。没有按近似名字替代。
- N16R8 与 N8R8 使用不同符号 UUID、边界和引脚坐标，41 号地脚所在位置也不同。程序按本次符号几何生成引线，电气连接按逻辑脚号处理；共同封装实际读到相同 UUID 和 49 个焊盘图元。
- 多个合格匹配、搜索不完整、错误厂家/型号/库、符号脚号/名称/坐标异常、封装焊盘或边界变化会阻断。候选缓存失效会重新搜索，缓存命中仍会读取实际符号和封装。开发期间另有首次成功探测保留在本地 work/runtime-n16-first，最终归档以本页三组结果为准。
- 更新了旧版“任何非 N8R8 都不支持”的断言，改为验证 1U/未知型号被阻断；N4/N8/N16 的系列规则复用单独测试。既有规格型号锁定继续生效：--choose-model N16R8 不会把一个确认 N8R8 的详细规格偷偷改写。

61 项 Python 测试、13 项 JS 测试通过，共 74 项。新增覆盖 9 个系列候选共用规划且无 CAD 定位信息、容量差异、实时身份物化、缓存键/过期/损坏/成功后写入，以及使用真实库回读夹具的身份/逻辑脚/几何/封装/歧义/缓存复核/搜索上限门禁。JavaScript 测试验证只读解析不会创建工程。

## 结果与限制分别记录

当前系列规则可尝试 PCB 天线 S3-WROOM-1 的 9 个已核实订货型号；本次实际端到端验证了 N8R8、N16R8。其他 7 个仍须在使用时通过实时库与工程检查，没有宣称它们全部已测试。WROOM-1U/R16V/C3/经典 ESP32 需其他系列规则，不能直接套用。

仍限制外接稳压供电与 1–4 路 GPIO4/5/6/7 数字输出接口原型。符号包围盒需满足当前基础布局范围，封装需匹配参考焊盘几何。没有验证 PCB 布局布线、天线、制造、上电时序、实际电流、应用可用内存或实板功能。

缓存保存在忽略目录；提交的 cache-snapshot 仅是本次成功缓存的证据。缓存定位不继承工程通过状态，暖缓存运行仍完整检查新工程。历史案例按实际报告的哈希和具体电路范围登记。

工程执行时的选型快照保留了开发中旧版“仅 N8R8”限制文字，实际 generation_support、resolution-report、resolved-plan 和工程回读已为新系列路径；最终选择器说明已更新，原始执行快照没有改写。查看[证据目录](../../artifacts/runtime-matching/2026-12-06/README.md)和[最新使用说明](../runtime-matching.md)。
