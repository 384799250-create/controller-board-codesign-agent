# Wokwi 配套用户仿真验收

用户要求测试嘉立创生成的PCB时，使用 `runtime/docs/pcb-testing.md` 和 `examples/behavior/mixed-controller/pcb-test`，先核对实际PCB、焊盘网络和铜连接，再运行PCB派生数字测试台。原0.9开发板接口演示只属于固件测试，不是目标PCB验收。Wokwi不能直接导入整板仿真物理性能，不能通过换外观/藏开发板或只补文件指纹冒充整板模拟。格式0.2绑定目标PCB检查，0.1旧包不再具备PCB定稿含义；用户仍须对正确目标和版本实际反馈。

这是嘉立创 EDA 主交付链中的一个用户验收环节，不是通用仿真产品。先完成共享规格、嘉立创 EDA 原生可编辑原理图/PCB深度、对应固件及适用构建，再生成 Wokwi 工程。工程必须绑定设计修订、U1准确型号与网表、引脚映射、固件/构建哈希、Wokwi `diagram.json`/`wokwi.toml`、模型版本和场景。

## 覆盖与模型

每个设计组件在覆盖表中标为：

- `native`：Wokwi 官方部件，仍只代表其公开的模拟器行为；
- `custom`：项目内编译的 WebAssembly 数字芯片；
- `behavioral_substitute`：测试夹具、指示灯或协议仪器，只验证声明的接口行为；
- `uncovered`：没有模型或未纳入本次场景。

自定义芯片按已核实的真实器件协议、寄存器、复位、时序和错误行为实现；首阶段范围是 I2C、SPI、UART。模型源码、`.chip.json`、`.chip.wasm`、协议契约和独立测试都要交付。测试仪器不能冒充传感器或实物负载，模型与固件互相迎合不能证明真实器件兼容。

## 用户交付

Agent 提供已连接工程、对应固件、模型覆盖、可操作步骤、预期行为、日志和反馈入口。用户只运行/操作工程并反馈现象，不手写 JSON。场景至少包含正常行为、异常/超时和一个复位或边界动作；协议仪器的每条响应还要核对对应 GPIO/UART/I2C/SPI 观察值。

`codesign_agent simulation prepare` 检查所有文件字节和映射并建立独立快照；`simulation check` 检查记录；`simulation observe` 导入宿主从实际 Wokwi 运行或用户原反馈整理的版本绑定观察。Agent 记录只可成为 `agent=passed`，用户反馈必须来自实际用户并成为 `user=accepted`；缺少用户反馈始终是 `pending`。设计、固件、模型或场景修订后，旧指纹观察不能复用。

Wokwi CLI 需要用户自己的 `WOKWI_CLI_TOKEN`，不在仓库或日志中保存。网页工程上传/公开分享/社区提交不是默认授权；不为验证绕过登录、付费或公开发布。CLI、VS Code 或网页实际运行均单独记账，未运行就写 `not_run`。仿真通过不等于嘉立创 EDA DRC/格式、PCB、BOM/CPL、工厂工程审核、热/RF/供电、下单、烧录或实板通过。

0.14 N8R8 案例在 runtime/examples/behavior/native-revision/ready。网页普通重启可能运行模板，须每次用 F1 → Upload Firmware and Start Simulation 重载当前合并 BIN，看到 READY 0000、PSRAM 8388608 再测。Hello, ESP32-S3! 是误载反例。用户只需用文字描述操作和实际现象，宿主按对应版本记录。

0.15 的 `runtime/examples/behavior/devkit-temperature/ready` 对应嘉立创 LM75B 0x49 扩展板。必须核对 J1 四线与 U1.7，再加载同包 BIN。观察启动配置、首读丢弃、正负温度、故障和恢复。预期日志在 acceptance.md。当前仅本地 WASM/驱动和官方离线 lint 通过，网页未确认运行，真实反馈仍待收集。不要将前例的串口记录用于本例。
