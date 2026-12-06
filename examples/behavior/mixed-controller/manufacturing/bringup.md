# 样板到位后的下载与首次测试

当前没有连接任何板、串口或电源。以下是供后续执行的步骤和命令模板，不能作为实测记录。先按原physical-test.md完成P01～P03（装配、断电检查及限流供电），再下载；详细行为测试继续按P05～P10执行。

## 接线

看顶面且板中文字可读，各排针从左到右均为1、2、3、4：

| 接口 | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- |
| J1 | 3V3 | GND | EN | BOOT/GPIO0 |
| J2 | OUT1/GPIO4 | OUT2/GPIO5 | OUT3/GPIO6 | OUT4/GPIO7 |
| J3 | 3V3 | GND | 板TX/GPIO43 | 板RX/GPIO44 |

外部3.3V±0.1V电源能力≥600mA：正极到J1.1，负极到J1.2。UART适配器使用3.3V TTL逻辑，TXD到J3.4、RXD接J3.3、GND接J3.2；适配器VCC悬空。板无稳压/USB/RS-232电平转换/自动下载，J1.1与J3.1同网，避免多路电源相连与UART反向供电。DTR/RTS不接本板。输出只接高阻示波器/逻辑分析仪。

## 手动下载模板

1. 确认电源和接线、板版本及待烧写3个BIN的SHA256；关闭占用端口的串口终端。
2. 将J1.4（BOOT）接GND；J1.3（EN）短暂接GND再释放，保持BOOT低进入ROM下载。确认实际COM端口，不能猜COM3或扫描后自动选中设备。
3. 在包含bootloader.bin、partitions.bin、firmware.bin的文件夹，用已核实的esptool执行下方模板。`<实际COM端口>`和Python/模块环境必须替换成实际值；命令本轮未运行。采用115200初始下载速度，成功后可按实测再提高，不假设自动复位有效。

```powershell
python -m esptool --chip esp32s3 --port <实际COM端口> --baud 115200 --before no_reset --after no_reset write_flash --flash_mode dio --flash_freq 80m --flash_size 8MB 0x0 bootloader.bin 0x8000 partitions.bin 0x10000 firmware.bin
```

4. 烧录校验完成后释放BOOT，再让EN短暂接地并释放，启动应用。`--after no_reset`不会自动运行应用，因此这一步要实际操作。若连接失败，核实供电、地、TX/RX和BOOT/EN时序，保留日志，不轮询其他设备。
5. 115200 8N1无流控读取完整启动记录，应有`READY 0000`和`PSRAM 8388608`；通过物理测量确认J2初始低。二级bootloader配置运行QIO，ROM镜像/烧录头为DIO/80MHz是本构建的真实设置，勿仅为字符串一致擅自改成QIO。

偏移来自本轮实际flasher_args.json，交付文件名经过明确映射：原bootloader/bootloader.bin→bootloader.bin，partition_table/partition-table.bin→partitions.bin，mixed_controller.bin→firmware.bin。供应的flash-plan.json保存偏移/长度/哈希及手动复位选项。没有自动烧录脚本，避免模板在未知硬件上被误执行。

首次功能序列：`GET`应为`STATE 0000`；`SET 1 1`应仅J2.1拉高；`ALL 0`应全低；`PING`续期；`GET`和非法行不续期。发送一条合法置高命令后停止有效命令，测量5000ms租期到清零（本例目标上限5100ms，需设备波形而非只用主机时间）。覆盖四路、复位/掉电和错误帧恢复；失败保留实际值与原始日志。

每块板记录序号、PCB/固件版本哈希、物料批次、返修、仪器、接线照片、供电波形和完整UART日志。PSRAM打印、首件点亮或一次命令成功均不能代替全部实板验收。
