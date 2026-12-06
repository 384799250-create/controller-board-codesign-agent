# 只读参考源码、仅交付硬件：Basic Console案例

本例验证“有参考源码，不生成或修改固件”。用户同意这一验证方向，宿主选择真实上游示例、固定版本并组织需求。已有硬件指锁定的N16R8接口设计，不是已购实物；参考程序是官方示例，不冒充完整商业产品固件。

上游：[Espressif ESP-IDF Basic Console](https://github.com/espressif/esp-idf/tree/67c1de1eebe095d554d281952fde63c16ee2dca0/examples/system/console/basic)，标签v5.4，实际提交 `67c1de1eebe095d554d281952fde63c16ee2dca0`。只读快照包括应用、配置、命令组件、UART/控制台依赖及许可证，共28份文件。每份保留原始字节和SHA256；这是接口分析所需的选定文件，不是完整可构建SDK。

## 工作模式

hardware_only；generate_firmware=false；reference_source=reference_console；reference_modification=forbidden；firmware=null。硬件选项和源码参考关系在共享契约/规划中保留，不能删除参考关系来通过仅硬件门禁。

本轮不运行上游C程序、不生成或修改应用源码、sdkconfig或BIN，也不编译/烧录。下载的.c/.h是原样参考副本，不是本轮生成的固件。参考分析由宿主完成，verify.py只复核本例已记录的条件和产物，不是通用C/Kconfig分析器。

## 条件性接口结论

选定条件为“ESP32-S3目标 + 上游默认UART控制台 + 无自定义覆盖 + 普通匹配的ROM/bootloader默认UART0映射”。没有提供运行设备的实际sdkconfig或现成BIN，因此不能把该条件性分析说成已核实部署配置。

| 条目 | 依据与硬件结论 |
| --- | --- |
| 传输分支 | 应用按CONFIG_ESP_CONSOLE_UART_DEFAULT/CUSTOM选择UART，其他分支为USB CDC/USB Serial-JTAG。当前核对的是默认UART分支 |
| 引脚 | UART0 TX=GPIO43/模组脚37/J3.3；RX=GPIO44/模组脚36/J3.4；需外接3.3V逻辑USB-UART适配器并交叉TX/RX、共地 |
| 默认脚语义 | 默认宏给tx/rx传-1，UART驱动不重新布线，沿用默认映射；-1不表示引脚悬空，也不能当作任意可用脚。S3 SoC定义和SDK启动路径已追溯 |
| 串口格式 | 115200、8N1；uart_config未指定flow_ctrl，C零初始化对应UART_HW_FLOWCTRL_DISABLE=0，无需CTS/RTS |
| Flash | 上游defaults显式4MiB；N16R8物理目录容量16MiB足够，但多出的12MiB不会自动被这个配置使用。不能复用上一协同案例的16MiB/CONSOLE_NONE配置 |
| 分区/历史 | NVS为0x9000/0x6000，phy为0xf000/0x1000，factory为0x10000/1MiB，storage顺延为0x110000/1MiB，结束0x210000小于4MiB；这是静态推算，不是生成的分区二进制。应用镜像能否放进1MiB需未来构建核实 |
| NVS启动行为 | 源码在特定NVS初始化错误时擦除重建NVS；历史存储启用时挂载失败可格式化storage。这些是程序行为记录，本轮没有执行Flash写入 |
| Wi-Fi | 源码按配置注册Wi-Fi命令，S3模组具备2.4GHz Wi-Fi能力；联网、射频、天线/PCB、电源瞬态均未验证 |
| 睡眠/GPIO唤醒 | 命令可按用户参数设置唤醒脚，需逐脚检查SoC资格、外部电路和时序；不能把任意GPIO唤醒视为本板已覆盖 |
| J2扩展 | GPIO4～7及四路10k下拉保留，仅作扩展预留；参考应用启动路径没有将其固定为四路输出，不提供此前自写固件的控制/超时功能 |

原始源码行号/永久链接见 reference-analysis.json。USB传输、UART重映射或CONSOLE_NONE不能套用当前UART结论；当前工程没有USB连接器、D+/D-布线与保护电路。改变这些条件需新的设计决定和实际验证，不通过修改参考源码隐藏差距。

## 文件与复核

request.md是本轮原始验证需求；hardware.json是宿主从已有设计和参考资料组织的v0.2输入；acceptance.json记录全部预期网络和选定的工程输出目录。原始快照、下载错误、版本解析、EDA工程和命令在 artifacts/behavior/2026-12-06-reference-console。

在仓库根目录执行离线复核：

```powershell
python examples/behavior/reference-console/verify.py --evidence artifacts/behavior/2026-12-06-reference-console
```

复核读取真实网表/BOM/重开响应和参考哈希，检查源码未改、只做硬件/禁止修改选项未丢失、UART映射及Flash范围。USB、自定义UART、源码字节改变和修改权限改变作为负向检查。它不会执行固件，不以其他项目的编译结果替代本轮状态。

真实EDA复现使用新的目录：

```powershell
python skills/controller-board-codesign/scripts/run_tool.py validate examples/behavior/reference-console/hardware.json --output work/reference-console-validation-new
python skills/controller-board-codesign/scripts/run_tool.py generate examples/behavior/reference-console/hardware.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/reference-console-generated-new
```

CLI按实际安装位置检测。超时先核实会话和工程状态，保留部分工程，不能盲目重放。原型只包含原理图；产品PCB、编译、运行和实板均分别记录未执行。

Skill包包含本例输入/分析/复核脚本，完整参考快照和工程证据在仓库或完整案例交付包中；缺少快照时不能标记复核通过。许可说明保留在参考文件与快照根LICENSE中。
