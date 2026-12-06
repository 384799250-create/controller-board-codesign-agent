# 需求变更同步与基线锁定案例

本例在用户批准的变更同步阶段，由宿主组织受限基准：真实前版Basic Console适配设计作为baseline.json/baseline-hardware.json，N16R8等6个锁定器件身份不变，将逻辑通道1 GPIO4→6、通道3 GPIO6→4，通道2/4仍GPIO5/7，J2.1～4位置不变。已有设计不是实物，机器猫不参与架构或案例设计。

## 实际变更

| 接口 | 前版GPIO/模组脚 | 本版GPIO/模组脚 | 保留连接 |
| --- | --- | --- | --- |
| OUTPUT_1 / OUT_1 | 4 | 6 | J2.1 / R3.1 |
| OUTPUT_2 / OUT_2 | 5 | 5 | J2.2 / R4.1 |
| OUTPUT_3 / OUT_3 | 6 | 4 | J2.3 / R5.1 |
| OUTPUT_4 / OUT_4 | 7 | 7 | J2.4 / R6.1 |

UART0 GPIO43/44、115200 8N1/无流控、4MiB/DIO/40MHz、PSRAM未启用和分区保持不变；N16R8物理16MiB/8MiB分别记录。原有board_set/status/clear语义不变，没有5000ms租期；状态是最后成功下发的命令，不是实测电平。

27份固件源/配置文件中25份与前版字节相同，仅board_config.h按新绑定同步，CMake应用版本0.2.0→0.2.1。C核心和GPIO驱动无需改写，驱动使用新头文件；真实重新构建并核对新EDA。revision-source-diff.json在阶段证据中记录差异。上游映射/补丁和许可证保留，28份真实参考原件未改。

## 基线保护与执行

changes比较前后规格。锁定器件保护组件ID、角色、解析后的准确型号，允许本任务已约定的接线变化；候选不能通过改事实引用、删器件或删锁来绕过。必须提供实际前版，不会自动查找历史；输入校验不能证明外部事实或授权。

```powershell
python -m codesign_agent changes examples/behavior/change-sync/design.json --baseline examples/behavior/change-sync/baseline.json --output work/new-change-report
python examples/behavior/change-sync/sync_interfaces.py
python -m codesign_agent generate examples/behavior/change-sync/hardware.json --baseline examples/behavior/change-sync/baseline-hardware.json --cli <existing-cli> --output work/new-revision-project
```

sync_interfaces.py只为本案例从共享绑定生成/核对头文件，写入用--write；写前执行同一基线检查，不是任意固件生成器。已有头文件若未同步会被拒绝。总规格保留固件任务，硬件子规格仅关闭子任务固件交付；两者分别比较对应前版，不用硬件结果替代总任务。

需真实重新执行的任务记录在change-report中；报告本身的checks_not_run保留未执行，不改写成已完成。实际阶段证据另记新网表/DRC/重开、C核心测试、目标构建/SDK/镜像/分区与源码哈希。硬件子报告firmware_build=not_run保持原样。

## 本轮验证

- 12项基线/CLI门禁测试：合法交换、间接改型号、同型号换事实、删锁/删器件、仅排序变化、旧规格拒绝迁移、无副作用/不覆盖输出、生成前阻断及硬件模式不强制固件。
- 实际负向调用：改N8R8、删锁、删下拉均只生成阻断报告，没有工程或计划。旧头文件检测被拒绝，随后真实同步。
- 新EDA：13器件/10网络，严格DRC、格式0 error/1 warning/1 info和保存重开通过；实际只改变OUT_1、OUT_3网络，锁定器件均保留。PNG已看，UART标签/脚号密集限制保留。
- C11严格主机编译及行为测试、ESP-IDF5.4.0目标构建成功；BIN866736字节，Xtensa ELF，静态RAM35952字节；镜像0.2.1/4MB/DIO/40MHz校验有效，分区/PSRAM配置未变。构建前后源文件哈希一致。
- 旧头文件、旧网表、旧BIN和旧接口CSV不能冒充新结果，负向检查通过；全量113项Python通过。后端JS未改，本轮不重跑历史JS测试。

复核：

```powershell
python examples/behavior/change-sync/verify.py --evidence artifacts/behavior/2026-12-06-change-sync
```

verify.py核对此固定案例与真实证据，不自动分析任意源码；完整交付包或仓库证据必需。便携Skill包含源代码/基线/脚本，不含SDK、.pio缓存或本完整证据。构建依赖与短路径方式沿用reference-console-adapt说明，所有临时映射已清理。

本轮是新工程重生成，未实现任意手工工程/PCB无损增量修改；未上传、操作串口或实板测试。前版工程/源码/BIN/报告及其原始路径和哈希保持不变，也未达三个完整产品验收。
