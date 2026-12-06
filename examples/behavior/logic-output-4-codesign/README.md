# 四路 UART 输出：软硬件协同案例

本例由宿主根据用户同意的功能目标新写固件，没有参考已有应用源码。沿用并锁定前一案例的 N16R8、GPIO4～7 和接口方案，新增四路 10kΩ 下拉；已有设计不代表手上存在实板。总规格为 design.json，硬件子规格为 hardware.json，拆分依据和未转移的电路要求记录在 handoff.json。

## 硬件与固件约定

| 项目 | 约定 |
| --- | --- |
| 主控 | ESP32-S3-WROOM-1-N16R8；16MiB Flash，8MiB Octal PSRAM |
| 输出 | GPIO4/5/6/7 → J2.1/2/3/4；R3～R6 各 10kΩ 到 GND，仅高阻测量 |
| UART | UART0；TX GPIO43/模组脚37/J3.3，RX GPIO44/模组脚36/J3.4；115200 8N1，无流控 |
| 供电 | 外接 3.2～3.4V、至少 600mA；模组预算500mA，下拉最高总电流1.36mA，排针不供电给外部负载 |
| 初始化 | app_main 在启动串口接收之前将输出锁存器置0，再使能输出；复位高阻阶段由外部下拉偏置 |
| 超时 | 最近一次有效 SET/ALL 0/PING 完成后5000ms；GET 与非法命令不续期；按任务调度/串口处理粒度检测，不承诺硬实时截止 |

gpio_reset_pin 之前、ROM/bootloader、复位和掉电全过程没有实板波形记录。外部下拉是设计措施，不能据此声称整个上电过程已实测稳定低；保护、驱动能力和外部负载仍未验证。

## 协议

只接受区分大小写的 ASCII 行，以 LF 或 CRLF 结束，不接受多余空格或参数。四位状态按通道1、2、3、4排列，1为高，0为低。最多缓存32字节，非法控制字符或超长帧丢弃到下一个LF才恢复。输入异常或UART溢出不续期。

| 发送 | 行为 | 回复示例（预期，不是实板记录） |
| --- | --- | --- |
| SET 1 1 | 通道1置高并续期 | OK 1000 |
| SET 4 1 | 通道4置高并续期，其他状态保留 | OK 1001 |
| SET 1 0 | 通道1置低并续期 | OK 0001 |
| ALL 0 | 全部置低并续期 | OK 0000 |
| GET | 查询，不续期 | STATE 0001 |
| PING | 续期，不改状态 | OK 0001 |
| SET 5 1 | 非法，不改状态和有效命令时间 | ERR 0001 |
| 无有效命令达到5000ms | 独立超时处理，全部置低 | TIMEOUT 0000（只在此前有高输出时通知一次） |

固件就绪输出 READY 0000，随后输出 PSRAM <检测字节数>。复位时ROM仍可能先输出其他串口内容，客户端应等待READY；ESP-IDF应用与bootloader日志关闭，应用控制端口不与控制台共用。PSRAM检测代码已编译不等于已在实板读到8MiB。

非法命令本身不改变输出；若此时恰好达到租期截止，独立超时逻辑仍会关断。整个状态由单一任务管理；四个GPIO顺序写入，不保证跨通道同时翻转。

## 构建

用 Python 3.12 虚拟环境安装 PlatformIO 6.1.18，平台固定 espressif32@6.10.0，ESP-IDF包固定3.50400.0（5.4.0），Xtensa工具链固定14.2.0+20241119：

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install platformio==6.1.18
.venv/Scripts/python.exe -m platformio run --project-dir firmware -e n16r8
```

Windows应使用较短的项目/PlatformIO缓存路径，避免链接脚本命令超长。本机实际构建使用临时V:指向隔离工具缓存、W:指向本例目录，然后设置 PLATFORMIO_CORE_DIR=V:/、PLATFORMIO_BUILD_DIR=W:/firmware/.pio/short2-build，项目路径使用W:/firmware。不要把项目直接映射到盘符根目录：本轮已发现PlatformIO的源路径裁剪会把src变成rc。

CMake限制组件为src和PlatformIO需要的__pio_env，避免引入所有SDK组件。此工程按PlatformIO集成构建，不宣称可直接用任意版本idf.py构建。sdkconfig.defaults请求16MiB Flash、QIO、80MHz Flash、Octal/80MHz PSRAM与启动初始化；resolved sdkconfig与二进制镜像参数须在实际构建后核对。ESP-IDF 5.4会用DIO镜像头启动QIO配置，再由bootloader切换至Quad模式，二者不应混为错误型号。

本机工具依赖仅放在仓库work/firmware-tooling，没有改系统PATH，也没有把SDK/工具链放进Skill包。包从0.3起包含案例C源码和构建文件，并排除.pio/build缓存；旧阶段报告按当时包内容保留。

## 检查

在仓库根目录运行（新的硬件输出目录，CLI路径按实际环境）：

```powershell
python -m codesign_agent validate examples/behavior/logic-output-4-codesign/design.json --output work/logic4-total-new
python -m codesign_agent generate examples/behavior/logic-output-4-codesign/hardware.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/logic4-hardware-new
python examples/behavior/logic-output-4-codesign/firmware/sync_contract.py --hardware-output work/logic4-hardware-new --sdkconfig examples/behavior/logic-output-4-codesign/firmware/sdkconfig.n16r8
```

sync_contract.py从共享规格生成/核对board_config.h，并单独读取实际EDA网表、实际sdkconfig，检查输出、下拉、UART和内存模式；不等于实板验证。核心C状态机可用本机C11编译器编译src/logic_control.c和tests/test_logic.c，包含src目录并启用-Wall -Wextra -Werror，再实际运行测试程序。

## 烧录与实板测试（本轮未执行）

制作硬件前仍需完成PCB、天线/供电/时序和电平检查。只接3.3V逻辑USB-UART，TX接J3.4，RX接J3.3并共地，外部稳定供电；不得给同一电源轨并联两个独立供电输出，也不能直接接5V/RS-232逻辑。

当前无自动下载电路。手动拉低BOOT并脉冲EN进入下载模式，烧录后释放BOOT并复位EN。可在核实设备与串口后手动用PlatformIO上传，或按交付的实际flasher参数写入对应二进制。本轮没有运行上传命令或操作串口设备。

用示波器/逻辑分析仪检查上电/复位到READY的四路电平，再验证每路开关、非法命令不改变状态、GET不续期、PING续期、5000ms附近关断、噪声/过长帧恢复。实际串口时序、PSRAM容量/稳定性、物理上下电与外部驱动能力均须另记实测证据。
