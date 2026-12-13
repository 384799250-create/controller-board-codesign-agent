# 用嘉立创原生 PCB 准备实板验收

输入来自实际自设计的 PCB2，位置图、接线、清单与适用固件对应同一版。直接打开生成的 `index.html` 选点或打印，不需要安装服务器。查看不等于已校验证据；复核请运行下面的 verify。所有步骤均为待测。

| 选择 | 物理对象 | 先核对 | 输出 |
| --- | --- | --- | --- |
| `en` | [N8R8 四路模组底板](../native-revision/README.md) | J2.1～4 是 GPIO6、5、4、7；J3.3/4 是 TX43/RX44；固件 0.3.1 | 79 焊盘、58 过孔、12 项检查 |
| `kit` | [LM75B 温度扩展板](../devkit-temperature/README.md) + 采购的 DevKitC-1-N16R8 v1.1 | J1.2/3 分别接成品板 J1.12/15，GPIO8/9，地址 0x49，100 mm 线束 | 18 焊盘、7 过孔、7 项检查 |

## 用随包案例

在仓库根或 **0.18 便携包的 runtime 目录**执行。已用 Python 3.12、Shapely 2.1.2 验证；Pillow 可选。输出目录每次换新，避免覆盖记录。此处复用现有波形，无需安装 ngspice、嘉立创软件或接入实物。

```powershell
python -X utf8 examples/behavior/pcb-bench/prepare.py en --output work/en-plan-01
python -X utf8 -m codesign_agent bench verify work/en-plan-01

python -X utf8 examples/behavior/pcb-electrical/workflow.py kit --output work/kit-flow-b01
python -X utf8 examples/behavior/pcb-bench/prepare.py kit --output work/kit-plan-b01 --workflow work/kit-flow-b01 --base-revision 13
python -X utf8 -m codesign_agent workflow check-bench work/kit-flow-b01 --revision 14
python -X utf8 -m codesign_agent workflow serve work/kit-flow-b01 --port 8765
```

浏览器打开 [测点与验收计划](http://127.0.0.1:8765/?stage=bench)。选“查看板面测点与验收单”→ J1.3 → K04 → 线电容增加 20%，对照 SCL 高脉宽。直接打开独立 HTML 只有本版测点，不查询流程、审核或波形。网页服务用 Ctrl+C 退出。已有工作流先执行 `workflow check`，以实际版本为准。随交付工作流多了一次真实求解，所以是 v15。

## 换成自己的同类工程

宿主从同一版真实工程取得设计规格、PCB 检查清单与五项输入（原生 PCB、编辑器回读、网表、原始 Gerber 包和制造 ZIP）、单板 IPC-D-356A。有匹配固件时同时提供合并 BIN 和构建 ELF。例：

```powershell
$p = 'examples/behavior/devkit-temperature/ready/project'
$m = "$p/hardware/pcb-test-manifest.json"
$i = "$p/hardware/pcb/release/ipc356.ipc"
python -X utf8 -m codesign_agent bench prepare $m --design "$p/design.json" --ipc $i --image "$p/firmware-merged.bin" --elf "$p/build-proof/compiled/firmware.elf" --output work/kit-plan-02
python -X utf8 -m codesign_agent bench verify work/kit-plan-02
```

若约定仅硬件，按真实设计决定是否有适用的既有镜像。以下变体不生成固件、参考未授权修改，沿用相同探头 PCB，外接线长为 75 mm，只列 K01～K04，不继承 100 mm 的固件或验收记录。

```powershell
$d = 'artifacts/behavior/2026-12-13-devkit-temperature/hardware-only-75mm/input.json'
python -X utf8 -m codesign_agent bench prepare $m --design $d --ipc $i --output work/kit-hw-03
```

只支持这两类已核实的板、嘉立创专业版 4.1.126 的已知导出及列出的测试条件。不是任意 IPC 解码器。其他拓扑、工艺、受测应用、负载、总线和实测标准先核实再适配，不应强换器件。

## 拿到什么

- `plan.json`：规格、板版、物料与 C 编号、逐点来源、对应固件摘要、步骤和判据。计划指纹按去掉指纹字段后的规范 JSON 计算，区别于文件字节哈希。
- `points.csv`：元件面俯视，排针朝下。原生 mil 可为负，毫米坐标从板框左下向右、向上增加。飞针序号和 IPC 行号从 1 起。飞针导出含重复通孔记录，不能按行数计算物理点数。
- `index.html`、`checklist.md`：板面图和验收单。点击排针、焊盘或过孔可高亮同网并查关联步骤；放大后拖动或按方向键。板图只画原生线段，不含铺铜和阻焊。打印建议 Chrome、A4、100%、关闭浏览器额外页眉页脚，保留背景图形。
- `sources.zip`：复核用的 8 或 10 份输入，不能代替完整嘉立创 EDA 原生可编辑工程。验证时重算 PCB/CAM 和各导出文件，不用网页显示替代核验。

实物到位后另存样板编号、装配批次、实际镜像、仪器与校准、环境、读数、波形、日志和异常，不改验收快照。用户反馈、工厂回复、实板数据各自保留。详见[验证范围](../../../docs/pcb-testing.md)和[工作流](../../../docs/workflow-web.md)。
