# 嘉立创主交付链中的 Wokwi 用户验收

项目用于参加嘉立创比赛，硬件交付明确为嘉立创 EDA 原生可编辑工程，以及原生 BOM、准确立创 C 编号、按约定的 PCB/制造文件和工程审核。Wokwi 是“原理图与可运行固件 → Agent 自测 → 用户交互仿真验收/反馈修正 → PCB 定稿与制造审核”中的配套环节。已有制造证据不撤销；仿真通过不替代嘉立创工程或制造/实板结果。参赛目标不表示已报名或赛事审核通过。

宿主准备全部工程、接线、固件、覆盖表、场景和记录，用户无需手写 JSON。只有已有/约定提供可运行固件时进入交互仿真；仅硬件且无可运行固件的任务可用 `not_applicable` 和具体理由，不强制生成代码。主控由产品决定，不为Wokwi缺模型静默更换已锁器件；跨主控和固件生成/参考/修改三个独立选项保持。

## 工具

```text
python <skill>/scripts/run_tool.py simulation prepare <candidate.json> --output <new-session-dir>
python <skill>/scripts/run_tool.py simulation check <session-dir>/session.json --output <new-check-dir>
python <skill>/scripts/run_tool.py simulation observe <session-dir>/session.json --observation <actual-observation.json> --output <new-observed-session-dir>
```

prepare返回0代表可追溯快照准备成功，观察为空，用户仍pending。check/observe仅在本仿真记录完整且没有uncovered组件时返回0，其余记录有效但未完成返回1；文件/结构/哈希/旧反馈错误返回2。输出必须新建，observe复制为新快照，不修改前版。工具不执行Wokwi，也不认证用户身份或判断原始日志真实性；宿主须实际操作并保留原始来源，不能只把标签填成通过。

本例可直接对 `runtime/examples/behavior/mixed-controller/simulation/ready/session.json` 执行check，或打开其中project使用Wokwi。返回1是用户pending及未覆盖项的预期结果，不是安装失败。便携目录整体移动后路径继续可复核。

## 候选与版本绑定

兼容格式 `simulation_version=0.1`（固件接口证据）与 `0.2`（增加目标PCB绑定）；宿主可参照示例构造：project_id、revision、applicability/reason、files、target、mappings、auxiliary_mappings、coverage、models、scenarios。所有文件都带id/role/name/path/sha256，prepare复制为project下的相对路径。指纹包括设计修订、全部文件哈希、引脚、模型、场景和覆盖，排除源文件物理路径。

- 必须有合法设计规格和相同项目身份。交互仿真额外要求嘉立创原生eprj3及完整工程子文件、实际网表、可运行固件、构建记录、diagram和wokwi配置。
- target保留准确硬件型号、原生U1位号、模拟器部件类型及明确的硬件脚/EDA脚名/模拟器脚名映射。工具比较共享绑定、嘉立创网表物理脚/网络与Wokwi实际连通；auxiliary_mappings可绑定共享规格facts中的UART等辅助脚。它核对声明，不能凭空认证手册脚别名。
- Wokwi配置首版接受简单`[wokwi]` version/firmware/elf、`[[chip]]` name/binary及整行注释；仅使用简单单/双引号相对路径。其他TOML功能/网络/SD配置先扩展适配，不默默忽略其加载路径。实际加载的固件/模型/定义文件必须与候选一致。
- coverage逐项包含共享设计组件和全部嘉立创网表位号，标native/custom/behavioral_substitute/uncovered、关联模拟器part和局限。遗漏与重复位号被拒绝；有uncovered时保留缺口，不能宣布整板完全模拟。仿真记录门禁保守阻断PCB定稿记录完成，工程准备可继续，实际电气/制造门禁独立。
- 自定义模型绑定源码、真实WASM、`.chip.json`、协议契约、独立测试与版本；role区分device/test_instrument。WASM头检查不是编译证明，实际编译与测试日志另存。以I2C/SPI/UART为首阶段数字接口，不承诺自动补MCU CPU、模拟电路、RF或任意外设。

## 从缺模型到项目自定义数字外设

宿主先研究准确器件和官方Wokwi支持。确实没有模型时，记录协议来源版本/页码和未覆盖行为，再在本项目创建C/WASM模型，保留锁定器件身份。I2C记录7位地址/ACK-NACK、寄存器指针、读写权限/复位、字节序、repeated START和IRQ；SPI记录模式/位序、CS边界、命令/状态、短帧/中断事务；UART记录波特率/数据位/停止位、帧边界、缓冲溢出、响应/复位/超时。实现范围由真实产品决定，不用虚构寄存器填满模板。

独立测试以手册或已确认接口为oracle，至少覆盖正常、复位、错误输入和关键边界。测试仪器只证明所测行为，不能用固件逻辑直接复制成模型后声称真实兼容。`build-model.py`支持显式WASI SDK路径，编译到新目录并记录命令/版本/源码/二进制哈希；不下载SDK、不上传、不替换已有产物。已有 UART 测试仪器及 I²C 温度器件两个项目内模型；SPI 仍是方法与记录能力。

## 运行、反馈与改版

Agent实际运行记录actor=agent/source_kind=agent_execution；用户真实操作/原反馈为actor=user/source_kind=actual_user_feedback，含participant、带时区observed_at、当前candidate_sha256、每个场景的passed/failed/blocked/not_run和哈希证据文件。用户可以直接用文字/截图/日志反馈，宿主整理和导入；工具不要求用户填写这些字段。Agent日志不能复用为用户反馈。没有用户操作或反馈始终pending，用户拒绝或发现问题就修正和重跑。

改版必须重新prepare并重新验证，不修改旧session指纹或把旧观察改绑新指纹。check阻断旧设计/旧固件/旧模型/旧反馈。Agent、用户、实板、工厂分别记账，记录完整也不宣称已投产。

CLI需用户自己的WOKWI_CLI_TOKEN，VS Code授权按当前官方规则处理；不收集或公开凭据，不购买订阅。网页可在未保存的临时工程中上传模型源码/固件运行，但公开保存、分享或社区提交另需明确授权。当前实际验证通过网页临时工程完成，本机CLI没有令牌；网页会重新编译同源模型，未捕获其服务端WASM字节，不能声称与本地WASM逐字节相同。


## 目标PCB数字测试台（0.10）

用户要测嘉立创生成的PCB时，优先使用`runtime/examples/behavior/mixed-controller/pcb-test/ready/session.json`。0.2须有pcb_test报告/源文件、真实端点映射、电阻值和原理图脚别名来源；运行前按[目标PCB测试](pcb-testing.md)重核实际板/CAM。新目标接线已实际8/8及手动/超时通过，用户pending，C1～C3瞬态未覆盖。旧`simulation/ready`保留0.9历史，只算固件接口；它的观察不能继承为目标PCB接受。静态CAM图不是仿真，Wokwi未实现整板物理模拟。

## 0.13 的目标与反馈

现有四路 UART 测试台必须保留 manual、timeout 和 vectors，目标板还要有 target_pcb；串口辅助映射要和原生别名、网络和封装脚一致。重新检查旧 session 可生成 v0.2 报告，包含设计、固件、PCB/CAM 五项来源和观察证据哈希，candidate_sha256 同时绑定模型和场景。mixed_ctrl 实际板的 C1/C2 去耦与 C3 复位电容、温度板 C1 分别列入物理验证。其他未覆盖项继续单列并阻止数字完成。用户数字操作接受也不能关闭瞬态、制造和实板缺口。记录导入见[网页和本地工作流](workflow-web.md)。

## 网页重复启动（0.14 实测）

网页临时工程用 F1 → Upload Firmware and Start Simulation，每次重新开始都重新选中本版合并 BIN。绿色重启按钮曾返回示例 sketch 的 Hello, ESP32-S3!，不能计为目标固件。N8R8 例必须先看到 READY 0000 / PSRAM 8388608，并核对实际加载文件。网页按 C 源编译，本地 WASM 另测，不推断二者字节相同。见[新案例](../examples/behavior/native-revision/README.md)。

## 0.15 的 I²C 传感器

[LM75B 验收单](../examples/behavior/devkit-temperature/ready/acceptance.md)包含目标 PCB、启动、带符号边界、断连恢复、错误配置和越界六个场景。载体仅执行 S3 数字行为，扩展板五件中 U1 是自定义芯片、R1/R2 采用原生模型、J1 是接线替代、C1 未覆盖。地址从真实 U1.7 绑带和网表派生。模型只支持本例需要的寄存器子集，见[协议契约](../examples/behavior/devkit-temperature/model/contract.md)。

`expansion-simulation` 打包时重算 CAM，核对镜像和接线。此后 `simulation check` 核对绑定和已有证据，不会重跑仿真。C→WASM、主机和独立配对测试、官方离线 lint 已完成；网页版未确认启动本例 BIN，Agent not_run、用户 pending。不能沿用 UART 样例的网页通过记录。
