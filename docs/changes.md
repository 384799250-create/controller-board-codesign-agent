# 设计版本比较与基线锁定

v0.2详细规格的locked_components原本只校验引用。changes新增前后版本比较，validate/plan/generate可用--baseline在其他门禁/EDA操作前执行相同检查；不带基线的旧调用保持原行为，不宣称自动发现历史或全局强制锁定。

```powershell
python -m codesign_agent changes new.json --baseline previous.json --output work/new-change-report
python -m codesign_agent validate new.json --baseline previous.json --output work/new-validation
python -m codesign_agent plan hardware-new.json --baseline hardware-previous.json --output work/new-plan
python -m codesign_agent generate hardware-new.json --baseline hardware-previous.json --cli <existing-cli> --output work/new-engineering
```

宿主从用户变更请求整理候选，基线必须是实际前一版本，不能把候选传两次来冒充保护。两份规格先通过现有一致性检查，v0.1不自动迁移。输入原字节SHA256随change-report保存；报告不授予修改源码或更换器件的权限。

锁定保护组件ID、角色与解析model_fact后的准确型号，覆盖同一事实值改变和替换事实引用；候选不能移除前版锁定声明、删/改ID来解锁。同型号引用另一个事实可以通过，允许根据已约定任务重新接线；锁定不是冻结全部网络、预算与外部事实。电压/资源/器件范围等仍需原门禁。报告不提供force解锁；确需换锁定器件时，宿主先记录对应明确设计决定和新基线，不改写历史。

报告比较来源/事实/器件/供电/引脚/网络/功能、工作选项及解析后的共享绑定，忽略集合顺序变化。列出受影响功能和需重做的规格/接口、工程回读/DRC/格式/重开及按固件选项安排的源码/测试/构建/一致性任务。事实与供电等依赖采用保守失效范围；它只列任务，不能将任务存在当作已完成或继承旧工程通过结果。

状态：change_ready表示声明和基线锁定允许继续；unchanged表示未发现语义字段差异；blocked表示停止。changes退出0/1，非法文件或输出已存在退出2。阻断时只写change-report.json/md，不调用EDA、生成计划或固件。通过时plan/generate/validate的输出保留对应比较报告；后续EDA失败保留失败报告及变更依据。

硬件子任务与固件总任务分别比较各自实际基线，保留全部共享电路与绑定。当前工程以新目录重生成为主，未实现任意手工工程、PCB或固件无损增量编辑。GPIO头文件同步脚本是change-sync案例工具，不是通用驱动生成器；任意源码的语义修改仍由宿主完成并实际验证。

本例见examples/behavior/change-sync：N16R8等锁定器件不变，通道1 GPIO4→6，通道3 GPIO6→4，接插件通道位置不变；固件版本0.2.1。原版源码/工程/BIN及上游原件保留，PCB/实板未执行。

## 0.13：外部接线与内部选脚

改版报告 v0.2 将符号、主控物理脚、方向，以及同网的全部触点并列记录。锁定的 connector 除型号外还保护每个对外针脚的网络和信号：同型号 J2 调换第 1、2 脚仍会触发 LOCKED_CONTACT_CHANGED。只在主控内部交换 GPIO4/GPIO6 且外部输出顺序不变，可继续生成与复核。若还须固定具体 GPIO，宿主在 v0.2 规格的 endpoint_locks 中记录明确端点和来源，不能在候选中删除约束。

本阶段 S3-WROOM-1 固定 J3 电路从同一引脚表解析 TXD0/GPIO43/U1.37/J3.3 与 RXD0/GPIO44/U1.36/J3.4。声明任一 UART 事实即需完整 TX、RX、正整数波特率；两种四路控制应用还按原始要求固定 115200，检查器核对真实别名、网表两端和 SDK 后才写头文件。此规则不表示其他 S3 电路不能使用 GPIO 矩阵。旧版 v0.1 改版报告按原字段比较，仍检查新约束及前后真实网表。

## 0.14：在已有原生工程的副本上修改

`revise <候选> --baseline <前版> --project <前版.eprj3> --cli <嘉立创程序> --output <新目录> [--pcb]`。宿主提供前后真实规格，用户不用编写 JSON。适用范围、脚本和可离线重放的 N8R8 例子见[报告](verification/2026-12-13-native-revision.md)。原工程须关闭，输出在原工程之外。保留未知批注；歧义、锁定待改线、自定义 J2 标注和额外文件需先由宿主复核，不能自行删除用户文件。

不加 --pcb 时状态为 schematic_revised_pcb_stale，旧板、旧固件、仿真和制造记录不能作为新结果。加 --pcb 时仅接受指纹匹配的原版布局和 GPIO4/6 互换；拒绝未验证局部路径。board_revised 仅表示工程和局部 CAM 检查完成，固件、仿真与制造须后续独立执行。

## 0.15：成品板不变，扩展板改地址

[案例和复现命令](../examples/behavior/devkit-temperature/README.md)。系统预留 0x48，LM75B 的 A0 需改接 VDD33。保持开发板 SKU 和修订、J1 方向和位置锁、已有批注及未变走线。先检查地址、绑带和预留清单，再执行 `revise --pcb` 并核对来源工程和 ECO 结果。两次真实操作均在换线前出现 5 项 DRC，清除旧线、补 1 段新线并重铺后为 0。仅允许该配方的 0x48 → 0x49 变更；更换线束或行为不得套用本次编辑。固件必须重编译，新的用户验收、制造和实板按对应版本记录。
