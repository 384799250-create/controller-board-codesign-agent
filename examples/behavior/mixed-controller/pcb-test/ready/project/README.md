# 测试嘉立创 EDA 生成的目标 PCB

测试对象是完整原生PCB及其对应电路、固件。上一版0.9开发板上的8/8记录保留为固件接口演示，不能作为这块PCB的验收。

## 先看目标板

打开 `project/board-test/target-pcb.svg`：这是从实际制造铜层和原生焊盘坐标生成的目标板视图。它用于核对板和接口，不是交互仿真图片。原生工程仍在 `project/hardware/jlc-project`，保留所有子目录后在嘉立创EDA中打开eprj3。

`board-test/pcb-test-report.md`逐项列出J1电源/复位/BOOT、J2.1～4输出、J3串口及真实网络。工具直接解析PCB2.epcb2中的器件、封装焊盘、79个PAD_NET、189条铜线段和58个过孔，核对原生PCB/回读/网表，并实际重新构造Gerber铜区与镀铜孔连通图。改错焊盘、删铜线、增加短路或沿用旧回读会被拒绝，而不是只看固件能不能点灯。

## 分别验证

- PCB/CAM：本例13器件、10网、50个有网接触点、70孔的文件/连接检查。DRC来自与原生文件核对后的既有真实导出证据，不冒充本轮重新运行EDA DRC。
- 无源网络：从实际PCB导出值检查R1/C3复位RC、R2启动上拉、四路10k下拉、去耦连接。理想RC τ=10ms、90%充电约23.026ms；假设理想3.3V电源、无漏电/容差/寄生，结果不等于供电/复位合格。
- 固件/数字接口：`diagram.json`现在由**PCB实际网络**生成，包含R1～R6真实10k连接，按J3发送命令、J2观察输出。开发板图形只承担MCU执行内核，其USB/稳压器不属于目标PCB。C1～C3的真实瞬态行为不在Wokwi中建模。
- 整板物理性能：Wokwi不能直接导入eprj3/epcb2仿真整板。真实供电/EN/BOOT波形、带载输出、寄生参数、RF、热及加工/焊接，需要相应电路模型、专业分析或实板验证；本包没有把这些标为通过。

## 操作和状态

先确认目标PCB，再运行其数字测试台。Wokwi for VS Code打开project；网页方式使用diagram.json、uart-fixture.chip.c/.chip.json和firmware-merged.bin，在未保存的临时工程中运行，不公开发布。待READY后按SET1～4、QUERY、CLEAR及RUN，J2状态应与四路命令一致；5000ms失联应清零。

**本目标板数字测试台已由Agent在未保存的Wokwi网页工程实际执行。** 8/8 UART/GPIO向量、手动四路累加到1111、查询/清零、独立失联清零后查询0000通过。`ready/evidence`记录本轮页面控制台转录和运行输入关联，不继承旧0.9观察。网页重新编译同源C，未取得服务端WASM字节，不能声明它与本地WASM字节相同。

用户验收仍为pending；整板物理仿真未完成，工厂/实板没有放行。用户只需描述测试现象，宿主负责整理版本绑定反馈。原0.9的用户接受不自动等于目标PCB接受。可用`pcb-test project/board-test/pcb-test-manifest.json --output <新目录>`在仓库外重新计算实际PCB/CAM连接；需要shapely。
