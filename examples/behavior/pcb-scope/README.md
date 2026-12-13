# 按嘉立创 PCB 测点检查电压记录

先从[同版原生板、网表、制造铜层、飞针导出、IPC 和适用固件](../pcb-bench/README.md)取得测点计划。**温度板 J1.2 是 SDA，地在 J1.4；四路底板 J1.2 才是地。** 测点标签按自设计板的元件面俯视，不能把采购开发板上的同名排针当成测点。以下工具由宿主操作，用户提供原始导出与接线记录，无需编写 JSON。

| 计划 / 模式 | 同时采集的网络及可选位置（每网选一） | 参考地 | 最大间隔 |
| --- | --- | --- | --- |
| 温度板 K03 / rail | VDD33：J1.1、C1.1、U1.8 | J1.4 | 20 ns |
| 温度板 K04 / bus | VDD33：J1.1；SDA：J1.2 或 U1.1；SCL：J1.3 或 U1.2 | J1.4 | 10 ns |
| 四路 P03 / rail | VDD33：J1.1、C1.1、C2.1、U1.2、J3.1 | J1.2 | 20 ns |
| 四路 P04 / start、restart、reset | VDD33：J1.1；EN：J1.3、C3.1、U1.3 | J1.2 | 冷上电、断电恢复 10 µs；复位 5 µs |

网络相同不代表高频测量等效，先核实装配可达性、接地、实际负载、探头和仪器。温度板为 LM75B、0x49、100 mm 线束，另接 ESP32-S3-DevKitC-1-N16R8 v1.1 的 GPIO8/9。75 mm 纯硬件变体有独立计划，不能继承 100 mm 的回放。四路为 N8R8 新版模组底板，固件 0.3.1。

## 没有实板：重放已求解的工况

在仓库根或 **0.19 便携包 runtime** 中执行。已用 Python 3.12、Shapely 2.1.2 验证。每次用新输出目录。回放不需要 ngspice、嘉立创 EDA 或云服务。

```powershell
python -X utf8 examples/behavior/pcb-scope/replay.py kit --output work/kit-replay-01
python -X utf8 -m codesign_agent scope verify work/kit-replay-01/captures/bus-width --plan work/kit-replay-01/plan
python -X utf8 examples/behavior/pcb-scope/replay.py en --output work/en-replay-01
```

预期：温度板 10 份、39,418 点、4 个工况需复核；四路板 12 份、51,241 点、5 个工况需复核。第二条复算出 180 pF 工况 SCL 最短高电平约 3.958217 µs，小于 4.0 µs，`SCL_HIGH`。均为 `simulation`，0 份实测。脚本同时重建计划、复核每份归档、对照旧指标，输出 `summary.json`。

有计划时只看一个工况可用下列命令，或改成 `--case all` 生成分工况子目录。

```powershell
python -X utf8 -m codesign_agent scope replay --plan work/kit-replay-01/plan --study artifacts/behavior/2026-12-13-pcb-electrical/kit --case bus-width --output work/width-01
```

## 用合成样本检查 CSV 导入

[fixture-rail.csv](fixture-rail.csv) 有 61 点，故意在 400 ns 处跌落至 3170 mV。它只用于检验算法。

```powershell
python -X utf8 -m codesign_agent scope capture examples/behavior/pcb-scope/fixture-rail.csv --plan work/kit-replay-01/plan --source fixture --step K03 --mode rail --conditions "合成供电跌落，仅测试" --channel CH1=VDD33@C1.1 --output work/fixture-01 --ground J1.4
python -X utf8 -m codesign_agent scope verify work/fixture-01 --plan work/kit-replay-01/plan
```

预期 `source=fixture`、`screening=review`、`flags=["VDD_LOW"]`、跌落 130 mV。改为 `--ground J1.2` 并另用新目录应退出 2，不生成记录。

## 收到实物测量后

原始 CSV 用 UTF-8，可带 BOM。时间列在前，同一行的 1～4 个电压通道必须同步。只给本步骤所需的通道，不能用分别触发的几条波形拼接。接受 `time_s,CH1_V,CH2_V,CH3_V`，或两行 `Time,CH1,CH2,CH3` 和 `us,V,mV,V`。时间单位 s、ms、us（或 µs、μs）、ns；电压 V 或 mV。通道名为字母开头、至多 16 个字母数字，不区分大小写判重，映射保留原大小写。SDA、SCL、EN、VDD33 这些列名须与实际网名相同，SIM 前缀保留给模拟数据。十进制或科学记数，不省略单位，不猜倍率。允许负触发时间，时刻须严格递增，换算后绝对值不超过 100 s / 100 V。2～250,000 点，上限 16,000,000 字节。格式不符时保留原件和转换依据再适配，不删异常点。

`--source scope` 表示**提交者声明来自仪器，尚需核实**。下面只列参数形式；使用实际采集条件替换尖括号内的内容。不要把演示样本当实测。记录中含板号、执行人、接线等资料，按项目授权本地保管。

```text
python -X utf8 -m codesign_agent scope capture <导出.csv> --plan <本版计划目录> --step K04 --mode bus --source scope --ground J1.4 --channel CH1=VDD33@J1.1 --channel CH2=SDA@J1.2 --channel CH3=SCL@J1.3 --conditions "<供电、负载、线束与工况>" --serial "<板号>" --instrument "<仪器及设置>" --probe "<探头与倍率>" --calibration "<校准依据>" --captured-at "<含时区的ISO日期T时间>" --operator "<执行人>" --running-image <实际合并BIN的SHA256> --wiring <接线.txt> --output <新目录>
```

接线记录是独立 UTF-8 文本，包含与命令相同的完整板号、参考地，每个通道与实际针脚单列一行，例如：

```text
样板 <实际板号>
参考地 J1.4
CH1 J1.1 VDD33
CH2 J1.2 SDA
CH3 J1.3 SCL
```

未知运行镜像用 `unknown`，未运行用 `not_running`。计划带固件时这两项记为证据不足；不接受与本版不同的 BIN 摘要。对纯硬件计划不虚构镜像。冷上电或断电恢复另给 `--stable-s <秒>` 和 `--stable-basis "<如何确定供电稳定>"`，时刻须在同一采样轴内。不能用“EN 已高”反推稳定时刻。外部复位单用 reset，不混用稳定参数。

## 怎么读结果

- `trace.csv`、`scope.json`、`capture.zip` 放在同一新目录。仪器接线保存在 ZIP 中，仿真另含原始曲线和工况报告。用 `scope verify 目录 --plan 计划目录` 重算，命令退出 0 表示处理成功，2 表示资料或调用错误。必须另读 `screening`：超限或边界待查为 `review`；无超限但证据不全为 `insufficient`；`within_window` 仅说明该段所查项目未超限。风险 `flags` 和缺口 `issues` 会同时保留。
- 工作供电按 3.2～3.4 V，至少 1 µs；峰峰值取最大减最小，跌落取首点减最小。P04 按瞬时 VDD 的 25% / 75% 计算 EN 保证低时间，至少 50 µs；冷上电从约定稳定点算，稳定前异常另列。断电恢复还需核实钳位和放电。K04 以瞬时 VDD 的 30% / 70% 线性插值得到完整边沿，最长上升 / 下降不超过 1000 / 300 ns，最短 SCL 高、低分别至少 4.0、4.7 µs。少于 16 点、间隔过大、边沿采样不足、截断或重复穿越均要补查。
- 电压波形不能证明 I²C 地址、数据或 ACK 正确，也不能证明带载 VOL、总线协议、探头带宽、仪器校准、元件焊接或整板性能。另查原始记录、实物、程序、用户反馈和工厂审核。

## 导入和查看

在[已有流程](../../../docs/workflow-web.md)上先查版本。用脚本生成全部参考时，给 `replay.py` 另加 `--workflow 目录 --base-revision 当前版本`；或用下面的命令接收一份或多份新记录。不要重复执行两种导入。

```text
python -X utf8 -m codesign_agent workflow import-scope <工程目录> --capture <记录目录> [--capture <另一记录目录>] --base-revision <当前版本>
python -X utf8 -m codesign_agent workflow check-scope <工程目录> [--revision <历史版本>]
python -X utf8 -m codesign_agent workflow serve <工程目录> --port 8765
```

[测点与验收计划](http://127.0.0.1:8765/?stage=bench) → 查看波形与测点读数。按步骤、来源和结果筛选。点击读数放大，左右键读原始样本，点击测点回到原生板位置。旧计划、旧工况留在历史；未导入记录的版本没有波形页。每批 1～32 份，累计至多 512 份，另受工作流单份 JSON 2 MB 限制。保留失败和复测，不靠改名重复计数。仅真实新求解后才允许重复同一工况的相同模拟样本，仍为参考。来源是声明，文件摘要不能认证仪器、人员和实际接线。实板验收需独立报告，不能用波形、空白计划或截图代签。
