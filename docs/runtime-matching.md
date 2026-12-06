# 使用时匹配型号与系列电路

已实现：详细电路规格确定模组型号后，运行时查找真实库器件，核对其身份、符号和封装，再使用共用系列电路生成原理图。N16R8 没有单独编写器件 UUID/C 编号映射或完整电路配方。

## 当前范围

一份 `esp32s3-wroom1-family.json` 规则覆盖已核实订货目录中的 PCB 天线 WROOM-1：N4/N8/N16，及各自 R2/R8，共 9 个候选。它们复用外接稳压供电、EN RC、GPIO0 上拉、去耦、GPIO 排针与 UART 接口。

已执行实际端到端验证的型号为 **N8R8 和 N16R8**。其他 7 个型号可由同一规则尝试，但没有全部做过 EDA 端到端验证，仍须通过运行时检查。WROOM-1U、R16V、C3、经典 ESP32 等需要其他系列规则，不按名称相似程度套用。

基础阻容和排针仍使用已验证的固定库身份；本阶段自动搜索的是主控模组。没有生成 PCB、固件或实板结果。

## 使用

```powershell
# 只规划：明确表示 U1 尚待运行时匹配，不启动 EDA
python -m codesign_agent plan examples/hardware/s3_n16r8_gpio.json --selection examples/selection/s3_memory.json --choose-model ESP32-S3-WROOM-1-N16R8 --output work/n16-plan

# 实际查库、匹配、生成、导出与验证
python -m codesign_agent generate examples/hardware/s3_n16r8_gpio.json --selection examples/selection/s3_memory.json --choose-model ESP32-S3-WROOM-1-N16R8 --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --cache-dir work/eda-module-cache --output work/n16-generated
```

使用本机已检测到的 CLI 路径和新的输出目录。当前验证客户端为 `4.1.126.e878aa07`。--choose-model 不会覆盖详细规格已确认的型号；N16R8 应使用型号一致的详细规格。`select --design-spec` 同样可交接到系列规划，但不启动 EDA，不代表库匹配已经完成。

`module-configuration.json` 记录型号及 Flash/PSRAM 容量与总线类型，例如 N16R8 为 16384KiB Flash、8192KiB Octal PSRAM。该文件是硬件配置依据，固件状态仍为 not_generated，不等于写入了 SDK 配置或执行了编译。

## 运行时检查

1. 共享规格先通过模式、来源、电压/预算、拓扑和 GPIO 等门禁；从官方目录选取系列规则及该型号的 PSRAM 占脚限制。
2. 在受信库执行属性搜索和关键词候选发现，完整读取器件详情后，核对准确厂家型号、厂家、供应商、C 编号与来源库。搜索按页有上限；结果不完整、没有合格候选或多个合格候选时阻断，不取第一个近似结果。
3. 按系列官方逻辑引脚表核对全部 41 脚，允许明确的 GPIO/IO、EPAD/GND 等同义标注；检查坐标有效、引脚不重叠、符号落在当前布局可支持的范围内。
4. 检查实际封装的全部焊盘编号、位置、尺寸、形状、层及本体边界，与已核实的系列参考几何一致。参考几何包含 49 个焊盘图元；部分热焊盘重复使用 41 号，不等同于 49 个逻辑引脚。此检查不代表已完成 PCB、天线布局或制造验证。
5. 匹配成功后，再按实际库身份放置。连线坐标从当前符号几何取得，不复制 N8R8 的坐标。落盘、图页就绪与画布一致分别等待。
6. 回读全部连接，严格原理图 DRC、文件格式和关闭重开后的数量/身份/网络/DRC 分别检查；任一失败保留实际错误。

N16R8 的真实库符号与 N8R8 的坐标/边界不同，但逻辑引脚与封装可复用；实际输出 BOM/网表回读为 N16R8、C2913202。该 C 编号与器件 UUID 只出现在运行时结果、缓存或测试记录中，没有写入该型号的生成配方。

## 缓存

默认缓存在仓库工作目录 `work/eda-module-cache/`，可用 --cache-dir 指定。键包含型号、系列规则哈希与 CLI 版本。缓存只有在完整生成、严格 DRC、关闭重开复验通过后才保存，使用原子替换防止半份记录。

复用时仍实时读取器件，核对缓存身份，再重新检查符号和封装；过期/不匹配的定位记录会失效并重新搜索。每个新工程仍重新执行连接、DRC、格式和重开检查。缓存不继承上一个项目的通过结果，也不缓存采购价格和库存。

## 输出

| 文件 | 内容 |
| --- | --- |
| plan.json | 进入 EDA 前的系列规划；U1 的 lcsc_id 为 null、resolution 为 runtime_required |
| resolution-report.json | 实际匹配来源、搜索/拒绝记录、完整器件/符号/封装回读 |
| resolved-plan.json | 查库后的真实 C 编号和库身份，作为本次绘图依据 |
| module-configuration.json | 型号差异对应的容量/总线信息；未生成固件 |
| generation-report.json | 各检查、缓存和会话清理结果；runtime_match 单独记录 |
| evidence/ | 本机 API 文档、执行脚本、命令和真实响应 |
| project/、exports/ | 完整可编辑工程副本、实际 BOM/网表/PNG |

此次仍保留格式 0 error、1 warning（客户端缺省 CANVAS）、1 info（跨文档引用无法由单文件确认），与严格 DRC 零违规分开。选择器的历史案例也保持具体电路范围，新项目在选型时仍记未执行。

详细证据与限制见[运行时匹配验证](verification/2026-12-06-runtime-matching.md)。
