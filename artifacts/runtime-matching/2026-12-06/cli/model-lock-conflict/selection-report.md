# ESP32 模组选型报告

状态：`selected`

主推荐：**ESP32-S3-WROOM-1-N8R8**

已明确选择：**ESP32-S3-WROOM-1-N16R8**

按 Flash/SRAM/PSRAM 容量取满足需求的最小余量前沿，不推断价格或跨架构性能。

Flash 16MiB / SRAM 512KiB / PSRAM 8MiB；天线 pcb。

原理图生成支持：`runtime_match`。

工程交接：`blocked`。MODEL_LOCK_CONFLICT: design model differs from selected model


## 推荐与备选

以下型号均满足当前声明的硬约束。先选型，再按项目完成工程适配和验证。历史案例不作为本项目的通过结果。

| 定位 | 型号 | 考虑它的理由 | 工程准备情况 |
| --- | --- | --- | --- |
| 主推荐 | ESP32-S3-WROOM-1-N8R8 | 按 Flash/SRAM/PSRAM 容量取满足需求的最小余量前沿，不推断价格或跨架构性能。 | 已有受限配方，运行时重新核对 |
| 已选择 | ESP32-S3-WROOM-1-N16R8 | 你已明确选择此型号，后续按它进行适配与验证。 | 可复用系列规则，运行时匹配后验证 |

### 主推荐：ESP32-S3-WROOM-1-N8R8

优势与适用条件：

- SRAM 512KiB，超过声明下限 384KiB，可保留容量余量。
- 模组自带 PCB 天线，无需另选外接天线。
- 已有外接供电 GPIO 接口原型的生成配方；是否覆盖此项目仍需检查。

取舍与待核实事项：

- Flash 恰好达到声明下限，未额外预留容量；预算变化需重新评估。
- PSRAM 恰好达到声明下限，未额外预留容量；预算变化需重新评估。
- 需要保证 PCB 天线净空及外壳安装条件。
- 没有当前有效采购报价，不能判断价格优势。
- 此配置的 PSRAM 占用 GPIO：35, 36, 37。
- 目录环境温度范围 -40 至 65°C；运行性能与功耗待测。

验证状态：官方资料已核对；本项目的原理图、编译和实板检查均未执行。

历史案例：外接稳压 3.3V 的 GPIO4/5 接口原型，9 器件、8 网络；不代表其他电路已验证。

证据状态：`schematic_verified`；记录：`artifacts/selection/2026-12-06/selected-eda/generation-report.json`。

历史格式诊断：0 error / 1 warning / 1 info。

选定后的验证计划：

1. 核对该订货型号的符号、封装、供电与引脚限制。
2. 检查系列配方覆盖范围，并运行时核对器件与封装。
3. 生成工程后回读全部连接，执行 DRC、格式检查与保存重开复验。
4. 若需要固件，适配配置并进行真实编译和接口检查。
5. 制造后按本项目需求验证供电、启动、功能和稳定性。

### 已选择：ESP32-S3-WROOM-1-N16R8

优势与适用条件：

- Flash 16384KiB，超过声明下限 8192KiB，可保留容量余量。
- Flash 比主推荐多 8192KiB。
- SRAM 512KiB，超过声明下限 384KiB，可保留容量余量。
- 模组自带 PCB 天线，无需另选外接天线。
- 可复用 S3-WROOM-1 系列基础电路；使用时精确查库并检查引脚与封装。

取舍与待核实事项：

- PSRAM 恰好达到声明下限，未额外预留容量；预算变化需重新评估。
- 需要保证 PCB 天线净空及外壳安装条件。
- 没有当前有效采购报价，不能判断价格优势。
- 运行时匹配和本项目生成检查尚未执行；系列支持不代表该型号已实板验证。
- 此配置的 PSRAM 占用 GPIO：35, 36, 37。
- 目录环境温度范围 -40 至 65°C；运行性能与功耗待测。

验证状态：官方资料已核对；本项目的原理图、编译和实板检查均未执行。

历史案例：运行时查库与系列规则生成的外接稳压 3.3V GPIO4/5 接口原型，9 器件、8 网络；未编译固件、未实板测试。

证据状态：`schematic_verified`；记录：`artifacts/runtime-matching/2026-12-06/n16-cold/generation-report.json`。

历史格式诊断：0 error / 1 warning / 1 info。

选定后的验证计划：

1. 核对该订货型号的符号、封装、供电与引脚限制。
2. 检查系列配方覆盖范围，并运行时核对器件与封装。
3. 生成工程后回读全部连接，执行 DRC、格式检查与保存重开复验。
4. 若需要固件，适配配置并进行真实编译和接口检查。
5. 制造后按本项目需求验证供电、启动、功能和稳定性。

## 实际比较结果

| 型号 | Flash / PSRAM (MiB) | SRAM (KiB) | 天线 | 状态与原因 |
| --- | --- | --- | --- | --- |
| ESP32-S3-WROOM-1-N4 | 4 / 0 | 512 | pcb | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 0KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N4R2 | 4 / 2 | 512 | pcb | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 2048KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N4R8 | 4 / 8 | 512 | pcb | rejected：flash_kib: 4096KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N8 | 8 / 0 | 512 | pcb | rejected：psram_kib: 0KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N8R2 | 8 / 2 | 512 | pcb | rejected：psram_kib: 2048KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N8R8 | 8 / 8 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N16 | 16 / 0 | 512 | pcb | rejected：psram_kib: 0KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N16R2 | 16 / 2 | 512 | pcb | rejected：psram_kib: 2048KiB < 8192KiB。 |
| ESP32-S3-WROOM-1-N16R8 | 16 / 8 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1U-N4 | 4 / 0 | 512 | external | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 0KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N4R2 | 4 / 2 | 512 | external | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 2048KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N4R8 | 4 / 8 | 512 | external | rejected：flash_kib: 4096KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N8 | 8 / 0 | 512 | external | rejected：psram_kib: 0KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N8R2 | 8 / 2 | 512 | external | rejected：psram_kib: 2048KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N8R8 | 8 / 8 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N16 | 16 / 0 | 512 | external | rejected：psram_kib: 0KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N16R2 | 16 / 2 | 512 | external | rejected：psram_kib: 2048KiB < 8192KiB。；天线形式不符。 |
| ESP32-S3-WROOM-1U-N16R8 | 16 / 8 | 512 | external | rejected：天线形式不符。 |
| ESP32-C3-WROOM-02-N4 | 4 / 0 | 400 | pcb | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 0KiB < 8192KiB。；缺少集成功能：dual_core |
| ESP32-C3-WROOM-02-N8 | 8 / 0 | 400 | pcb | rejected：psram_kib: 0KiB < 8192KiB。；缺少集成功能：dual_core |
| ESP32-C3-WROOM-02U-N4 | 4 / 0 | 400 | external | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 0KiB < 8192KiB。；天线形式不符。；缺少集成功能：dual_core |
| ESP32-C3-WROOM-02U-N8 | 8 / 0 | 400 | external | rejected：psram_kib: 0KiB < 8192KiB。；天线形式不符。；缺少集成功能：dual_core |
| ESP32-WROOM-32E-N4 | 4 / 0 | 520 | pcb | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 0KiB < 8192KiB。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32E-N4R2 | 4 / 2 | 520 | pcb | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 2048KiB < 8192KiB。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32E-N8 | 8 / 0 | 520 | pcb | rejected：psram_kib: 0KiB < 8192KiB。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32E-N8R2 | 8 / 2 | 520 | pcb | rejected：psram_kib: 2048KiB < 8192KiB。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32E-N16 | 16 / 0 | 520 | pcb | rejected：psram_kib: 0KiB < 8192KiB。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32E-N16R2 | 16 / 2 | 520 | pcb | rejected：psram_kib: 2048KiB < 8192KiB。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32UE-N4 | 4 / 0 | 520 | external | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 0KiB < 8192KiB。；天线形式不符。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32UE-N4R2 | 4 / 2 | 520 | external | rejected：flash_kib: 4096KiB < 8192KiB。；psram_kib: 2048KiB < 8192KiB。；天线形式不符。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32UE-N8 | 8 / 0 | 520 | external | rejected：psram_kib: 0KiB < 8192KiB。；天线形式不符。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32UE-N8R2 | 8 / 2 | 520 | external | rejected：psram_kib: 2048KiB < 8192KiB。；天线形式不符。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32UE-N16 | 16 / 0 | 520 | external | rejected：psram_kib: 0KiB < 8192KiB。；天线形式不符。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |
| ESP32-WROOM-32UE-N16R2 | 16 / 2 | 520 | external | rejected：psram_kib: 2048KiB < 8192KiB。；天线形式不符。；GPIO5 为绑带脚；当前普通 GPIO 策略禁止使用。 |

## 官方资料

- [s3 v1.8](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf)，PDF 页码 2, 3, 4, 11, 12, 13。
- [c3 v1.7](https://www.espressif.com/sites/default/files/documentation/esp32-c3-wroom-02_datasheet_en.pdf)，PDF 页码 2, 3, 4, 11, 12。
- [classic v2.1](https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf)，PDF 页码 2, 3, 11, 12, 13。

## 范围与限制

- 仅比较已核实目录中的 ESP32 模组，不覆盖所有 ESP32，也不覆盖 STM32、裸片或开发板。
- 推荐依据为声明需求与数据手册；运行内存、实时性能、功耗、软件迁移和外设并发/复用尚未验证。
- SRAM 为物理总容量（C3 其中 16KiB 用于缓存），不是应用可分配空间；需求预算须另含系统/缓存/预留。
- 体积仅检查模组本体长宽高；没有计算天线净空、外接天线、连接器或整板面积。
- 价格和库存仅依据输入报价，未自动查询市场；单价不含天线、外围、PCB、税费或运费。
- 默认禁止绑带脚用于普通 GPIO；R8 按未启用 ECC 的 65°C/8MiB 配置筛选，不自动启用 ECC。
- 选型支持不等于工程已验证；PCB 天线 S3-WROOM-1 的已核实 N/R2/R8 型号可尝试系列规则，使用时核对器件/符号/封装；其他系列仍需适配。
