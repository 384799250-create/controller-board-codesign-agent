# ESP32 模组选型报告

状态：`recommended`

推荐型号：**ESP32-C3-WROOM-02-N4**

按 Flash/SRAM/PSRAM 容量取满足需求的最小余量前沿，不推断价格或跨架构性能。

Flash 4MiB / SRAM 400KiB / PSRAM 0MiB；天线 pcb。

原理图生成支持：`not_adapted`。

工程交接：`blocked`。GENERATION_NOT_ADAPTED: selected module has no verified schematic recipe


## 实际比较结果

| 型号 | Flash / PSRAM (MiB) | SRAM (KiB) | 天线 | 状态与原因 |
| --- | --- | --- | --- | --- |
| ESP32-S3-WROOM-1-N4 | 4 / 0 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N4R2 | 4 / 2 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N4R8 | 4 / 8 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N8 | 8 / 0 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N8R2 | 8 / 2 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N8R8 | 8 / 8 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N16 | 16 / 0 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N16R2 | 16 / 2 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1-N16R8 | 16 / 8 | 512 | pcb | eligible：满足已声明约束 |
| ESP32-S3-WROOM-1U-N4 | 4 / 0 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N4R2 | 4 / 2 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N4R8 | 4 / 8 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N8 | 8 / 0 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N8R2 | 8 / 2 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N8R8 | 8 / 8 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N16 | 16 / 0 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N16R2 | 16 / 2 | 512 | external | rejected：天线形式不符。 |
| ESP32-S3-WROOM-1U-N16R8 | 16 / 8 | 512 | external | rejected：天线形式不符。 |
| ESP32-C3-WROOM-02-N4 | 4 / 0 | 400 | pcb | eligible：满足已声明约束 |
| ESP32-C3-WROOM-02-N8 | 8 / 0 | 400 | pcb | eligible：满足已声明约束 |
| ESP32-C3-WROOM-02U-N4 | 4 / 0 | 400 | external | rejected：天线形式不符。 |
| ESP32-C3-WROOM-02U-N8 | 8 / 0 | 400 | external | rejected：天线形式不符。 |
| ESP32-WROOM-32E-N4 | 4 / 0 | 520 | pcb | eligible：满足已声明约束 |
| ESP32-WROOM-32E-N4R2 | 4 / 2 | 520 | pcb | eligible：满足已声明约束 |
| ESP32-WROOM-32E-N8 | 8 / 0 | 520 | pcb | eligible：满足已声明约束 |
| ESP32-WROOM-32E-N8R2 | 8 / 2 | 520 | pcb | eligible：满足已声明约束 |
| ESP32-WROOM-32E-N16 | 16 / 0 | 520 | pcb | eligible：满足已声明约束 |
| ESP32-WROOM-32E-N16R2 | 16 / 2 | 520 | pcb | eligible：满足已声明约束 |
| ESP32-WROOM-32UE-N4 | 4 / 0 | 520 | external | rejected：天线形式不符。 |
| ESP32-WROOM-32UE-N4R2 | 4 / 2 | 520 | external | rejected：天线形式不符。 |
| ESP32-WROOM-32UE-N8 | 8 / 0 | 520 | external | rejected：天线形式不符。 |
| ESP32-WROOM-32UE-N8R2 | 8 / 2 | 520 | external | rejected：天线形式不符。 |
| ESP32-WROOM-32UE-N16 | 16 / 0 | 520 | external | rejected：天线形式不符。 |
| ESP32-WROOM-32UE-N16R2 | 16 / 2 | 520 | external | rejected：天线形式不符。 |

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
- 选型支持不等于原理图生成支持；目前只有 ESP32-S3-WROOM-1-N8R8 有受限生成配方。
