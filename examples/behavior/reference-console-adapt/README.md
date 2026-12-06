# 有参考源码并交付适配固件：Basic Console

本例是用户同意第四种组合后宿主组织的受限自执行基准。沿用锁定的N16R8接口设计，不是已购实板。真实参考为Espressif ESP-IDF Basic Console v5.4，提交67c1de1eebe095d554d281952fde63c16ee2dca0；本轮新工作副本允许修改，上一只读案例和上游28份原件仍保持不变。

## 行为和差异

| 命令 | 约定结果示例（预期，非实板记录） |
| --- | --- |
| board_set 1 1 | OK 1000，将GPIO4置高 |
| board_set 4 1 | OK 1001，将GPIO7置高，其他不变 |
| board_status | STATE 1001，不写GPIO，显示最后成功命令状态 |
| board_clear | OK 0000，逐路置低，不保证同时翻转 |
| board_set 5 1 / board_set 1 01 / 参数多缺 | ERR usage，不写GPIO，不改变命令状态 |
| GPIO写入错误 | ERR_IO与部分成功状态，返回失败，不伪装清零全部成功 |

上游REPL完成行编辑/分词/历史/行长处理，合法命令可以含其允许的空格或引号，不复用前例严格行协议。没有5000ms租期/超时关断，输出保持到后续有效命令或复位；board_status不是物理电平测量。此接口只供高阻测量，不驱动外部负载。

启动时先复位GPIO并置锁存器0，再使能输出，最后初始化NVS/历史和启动REPL；四路10k下拉为复位高阻阶段设计措施，没有上下电波形实测。初始化失败走ESP_ERROR_CHECK；运行命令写失败时保留最后成功下发状态，clear可能部分完成。单一REPL任务持有命令状态。

保留help、系统常用、Wi-Fi和NVS；不注册可能重配置GPIO的light/deep sleep命令，相关上游组件原件仍保留。NVS和历史挂载的上游异常擦除/格式化行为未在设备上执行，Wi-Fi未联网测试。

## 硬件与配置

GPIO4/5/6/7→模组脚4/5/6/7→J2.1/2/3/4，R3～R6各10k到地；UART0 TX GPIO43/模组脚37/J3.3，RX GPIO44/脚36/J3.4，115200 8N1、无流控。需外部稳压3.2～3.4V、至少600mA，以及3.3V逻辑USB-UART，交叉TX/RX并共地。没有USB连接器或自动下载电路。

N16R8物理Flash16MiB/Octal PSRAM8MiB。本适配固件保留4MiB地址空间，选择DIO/40MHz，PSRAM未启用，不宣称使用全部物理容量。NVS0x9000/0x6000、phy0xf000/0x1000不变；factory0x10000/1.5MiB，storage0x190000/1MiB，结束0x290000，小于4MiB。应用槽扩大用于余量；本次866816字节镜像也可放入原1MiB槽，没有发生原槽溢出。改分区不代表已有设备历史数据已迁移，不应直接当原固件OTA升级包。

## 来源与修改

upstream-map.json记录18份原文件到工作目录的映射、SHA256与5份修改文件；adaptation.patch保留实际差异。src新增board_commands/board_control/board_config，构建改用本地cmd_*组件，避免依赖SDK examples绝对路径。上游CC0/版权注释、SDK及Wi-Fi/PHY许可证保留；新模块为CC0-1.0。原件快照及哈希在阶段证据reference-source和source-manifest.json中，不在便携Skill内重复携带。

## 构建与复核

PlatformIO6.1.18，espressif32@6.10.0，framework-espidf@3.50400.0（5.4.0），Xtensa14.2.0+20241119。本机复用前阶段work/firmware-tooling隔离环境，没有安装新软件。先核对28份相关SDK文件与固定上游一致，再在临时V:工具缓存和W:本例目录映射下构建W:/firmware；结束已移除自建映射。不应覆盖已有盘符。一般环境在短项目/缓存路径运行：

```powershell
python -m platformio run --project-dir firmware -e n16r8
```

项目按PlatformIO集成编写，不宣称任意idf.py可直接构建。便携Skill包含Kconfig.projbuild、LICENSE、本地组件、C源码、配置和差异文件，排除SDK/工具链/.pio缓存/历史产物。

在仓库根目录离线复核：

```powershell
python examples/behavior/reference-console-adapt/verify.py --evidence artifacts/behavior/2026-12-06-reference-console-adapt
```

复核器只核对此固定案例的来源/权限、总/硬件子契约、引脚头文件、实际EDA网表/重开、实际SDK/分区/镜像及文件哈希，不是通用C分析器；需要仓库证据或完整交付包。firmware/tests/test_board.c用主机C11编译器与src/board_control.c编译运行，覆盖四通道、非法参数、无副作用查询、写失败、部分清零与恢复；GPIO驱动/REPL的实际运行仍待实板。

## 本轮结果

真实原理图13器件/10网络、严格DRC、保存重开通过；格式0 error/1 warning/1 info，PNG已查看，UART文字仍较密集。真实目标构建生成866816字节BIN和32位Xtensa ELF，静态RAM35952字节；镜像ESP32S3/4MB/DIO/40MHz、校验和/验证哈希有效。硬件子报告保留firmware_build=not_run，父任务构建另记，不能用一项替代另一项。

PCB、烧录、串口操作、PSRAM/射频/时序/上下电及实板均未执行。四种组合各有受限证据，不等于三个完整产品案例或所有主控/任意参考固件已支持。
