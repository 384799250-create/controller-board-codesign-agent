# ESP32 模组选型报告

状态：`blocked`

工程交接：`blocked`。SELECTION_GATE: blocked

- 待确认 /requirements/min_psram_kib：提供软件框架及缓冲区的 PSRAM 容量预算；不确定时不能填 0。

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
