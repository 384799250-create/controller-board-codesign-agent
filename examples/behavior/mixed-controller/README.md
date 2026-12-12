# 混合输入案例与 PCB 交付

这是宿主按用户授权自拟的有限工程基准，用于补齐 mixed 的真实交付链。它不是用户已购实物清单、独立盲测或所有产品的自动设计保证。初始只锁定 J2 排针和通道顺序，主控由本轮目录比较推荐为 N8R8；此前案例多为锁定主控，本例不继承其结果。

原始需求见 request.md；inventory.json 保存初始锁定范围；selection.json 为待推荐需求；design.json 保留总任务，hardware.json 是不丢共享约束的原理图子任务。是否交付固件、参考源码和修改权限独立保留。本例参考自己的 logic-output-4-codesign 应用，允许修改新副本，原始 12 文件在阶段证据 reference-source 中保持不变。source-map.json/adaptation.patch 说明保留与修改；不是 Basic Console 参考案例。

交付包括：精确 N8R8/C2913201 与固定 C492403 排针的 13 器件/10 网络原理图、两层 PCB、固件源码与真实目标 BIN/ELF、BOM/坐标/网表/IPC356、制造铜层/阻焊/丝印/钢网/板框和合并钻孔文件。PCB 为 50.8×45.72mm，FR4、1.6mm、约 1oz。天线伸出板框，不在天线区域保留基板铜；装机仍须保留官方要求的净空并实测 RF。没有稳压、USB、ESD、负载驱动或自动下载电路，不是可接任意外设的成品控制板。

## 实际验证与复核

完整证据：artifacts/behavior/2026-12-06-mixed-controller；便携 Skill 不携带这些历史大文件。可在仓库根目录复核：

```powershell
python examples/behavior/mixed-controller/verify.py --evidence artifacts/behavior/2026-12-06-mixed-controller
python examples/behavior/mixed-controller/pcb/verify_gerber.py --folder artifacts/behavior/2026-12-06-mixed-controller/pcb/release --readback artifacts/behavior/2026-12-06-mixed-controller/pcb/final-readback.json
python examples/behavior/mixed-controller/firmware/sync_contract.py --hardware-output artifacts/behavior/2026-12-06-mixed-controller/generated --sdkconfig artifacts/behavior/2026-12-06-mixed-controller/compiled/sdkconfig.resolved.txt
```

第一、三项只依赖 Python 标准库。独立 Gerber 几何核查需 shapely，本机已有并实际使用；缺少时报告依赖缺口，不能用 recorded passed 代替新检查。该解析器只接受本例的 Gerber/Excellon 方言，未知指令拒绝；它不是通用制造文件查看器。

固件用 PlatformIO 6.1.18、espressif32 6.10.0、ESP-IDF 5.4.0 构建，环境 n8r8。8MiB Flash、80MHz，QIO 由二级 bootloader 配置；ROM 镜像头及 flasher_args 为 DIO/80MHz，这是该 IDF 的实际结果，不应只改镜像头冒充运行 QIO。Octal PSRAM 80MHz 开机初始化/内存测试已编译启用，真实检测值仍待实板。UART0 GPIO43/44，115200 8N1；应用控制台关闭，USB Serial/JTAG 辅助配置仍存在但本板不引出 USB，未验证该接口。

构建命令为 `python -m platformio run --project-dir <firmware> -e n8r8`。Windows 深目录可按实际需要使用经核实空闲的临时映射盘，退出后清理；本轮 V:/W: 创建/移除及输入/输出哈希均有证据。不要复用记录中的盘符而不检查占用，不把构建目录带入 Skill 包。

## 最终板与历史重开回读

复核最终板请用 [目标 PCB 检查](../../../docs/pcb-testing.md)，在仓库根执行（需要 Shapely，输出目录须为新目录）：

```powershell
python -X utf8 -m codesign_agent pcb-test examples/behavior/mixed-controller/pcb-test/ready/project/board-test/pcb-test-manifest.json --output work/mixed-final-01
```

实际板为 `pcb/final-project/pcb/PCB2.epcb2`，配套 `pcb/final-readback.json` 共 189 段，PCB1 是空模板。前面的 `verify.py` 仍读取 185 段的 `reopened-readback.json`，用于当时的重开 DRC、规则、焊盘与布线下限等复核。两份回读的器件、过孔和铺铜一致，但线段记录不同；旧回读不能代替最终原生板逐段核对。以上文件检查均不等于实板通电验证。

## PCB 重做顺序

已有最终工程可直接编辑。需要从新原理图复做时，在独立新输出副本打开本地 eprj3，确认 API/版本后执行 pcb/import.js（传 schematicId），取得新 pcbId；再执行 pcb/inspect.js 核对焊盘。使用 layout-plan.json 和 layout.js 布局关键电源/复位连接、接地孔及铺铜；这些坐标仅为本例，不可套到不同封装。用 route-start.js 启动本地嵌入式布线，route-status.js 传 jobId 查询到 completed、partial=false；不是收到 jobId 就通过。加 silkscreen.js、designators.js，readback.js 保存/回读并运行详细 DRC，最后 export.js 导出。全部调用须指向当前新 pcbId 并保存原始响应，不能对已完成板重复运行 create 脚本。

本例保留了多边形失败、坐标错位、修改直线后 ID 分裂以及格式问题的实际过程，位于 pcb/steps、development-scripts、failures 和 commands。不要重放失败探测来“修复”最终工程。最终 layout.js 已使用导出实证核实的闭合 L 多边形和 y675 电源线；实际铜层/钻孔坐标才是对齐依据。

最终可编辑副本在 pcb/final-project；严格格式为 0 error/0 warning/1 info，info 是跨文件板关联无法由单文件校验器独立确认，实际工程已回读关联与重开。原理图格式仍为 0 error/1 warning/1 info，分别记录。PCB 原始版本存在 5 个已知稀疏配置缺字段，只在关闭副本补齐配置，不改几何或校验器；原始字节与审计均保存。重开后 DRC 8 组检查为零违规/零失败项，规则只出现原生序列化的数值舍入与无上限 0→null，未放宽正值约束或关闭检查。

release/gerber.zip 是完整原始导出，里面的 Via.DRL 是完整 PTH.DRL 的 58 孔子集，不能把两个文件重复钻孔。release/fabrication.zip 保留完整 70 孔 PTH 文件及制造必要层，去掉冗余钻孔和绘图辅助层；原始文件保持不变。BOM/坐标原导出为 UTF-16，另提供 UTF-8 TSV；坐标为 mm、有负 Y，不移动原点。所有 13 个器件有坐标，J1/J2/J3 为 THT，实际贴装服务可只取 SMD，THT另行装配。

实板、通电、烧录、无线性能均未执行。按 physical-test.md 在实际样板和仪器到位后记录，不得把文件检查或编译标成实测。
