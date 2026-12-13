# 温度探头｜成品 ESP32-S3 开发板 + 嘉立创 EDA 扩展板

[需求原文](request.md)是宿主自拟基准。采购的主控是乐鑫 **ESP32-S3-DevKitC-1-N16R8 v1.1**；PCB2 是本次设计的 LM75B 温度扩展板。主控不在这块小板的 BOM 上。本项目用于参加嘉立创比赛，未声明已报名或赛事审核通过。

**打开新版**：将 [hardware/project](ready/project/hardware/project) 整个九文件目录复制到工作区，在嘉立创 EDA 专业版中打开其中的 [Codesign-kit_temp-588b2bcd31.eprj3](ready/project/hardware/project/Codesign-kit_temp-588b2bcd31.eprj3)，选择 **Schematic1 → P1、PCB2**。PCB1 和 Schematic1_1 是模板遗留。原件用于复核，在副本上编辑。

![从本版实际制造铜层绘制的扩展板](ready/project/hardware/pcb-check/target-pcb.png)

| 资料 | 适用范围 |
| --- | --- |
| [原理图](ready/project/hardware/exports/schematic.png) · [接线与实板验收单](assembly.md) | 100 mm 线束，开发板 J1.1 / 12 / 15 / 22 顺序接探头 J1.1 / 2 / 3 / 4。仅 3V3，SDA=GPIO8，SCL=GPIO9，A0 接 VDD33 |
| [原生 PCB BOM](ready/project/hardware/pcb/release/bom.tsv) · [可读副本](ready/project/hardware/pcb/release/bom-utf8.tsv) · [原生坐标](ready/project/hardware/pcb/release/placement.tsv) | C34565 ×1、C23162 ×2、C14663 ×1、C492403 ×1。开发板和线束单独采购；库存、贴装方向和工艺待核 |
| [原生导出目录](ready/project/hardware/pcb/release) · [工程审核提案](../../../artifacts/behavior/2026-12-13-devkit-temperature/manufacturing/review/production-report.md) | gerber.zip 保留原导出；fabrication.zip 只取 8 图层与 1 份完整 PTH 钻孔，不重复叠加 Via 子集。9 项阻断，不能作为已放行生产稿 |
| [对应源码](ready/project/firmware-source) · [目标 ELF 与 BIN](ready/project/build-proof/compiled) · [合并镜像](ready/project/firmware-merged.bin) | 本版 7 位地址 0x49，镜像 SHA256 `496becfb046fdd54d0c6a28a743ec6e62e00853fc7fcdcbf78692dbd5a03c1f0`。旧版 0x48 只用于回归 |
| [六个验收场景](ready/acceptance.md) · [模型协议](model/contract.md) · [当前状态](ready/simulation-report.json) | Wokwi 是配套数字测试。官方离线 lint 和本地模型/驱动通过，目标镜像在 Wokwi 中未确认运行，用户 pending；C1 瞬态和整机测量另验 |

## 离线复核

在仓库根或解压后 Skill 的 `runtime` 目录，用 PowerShell 执行。用户只需描述目标，下面的结构化输入来自宿主。输出目录须为新路径。

```powershell
$kitCase = 'examples/behavior/devkit-temperature'
$kitEvidence = 'artifacts/behavior/2026-12-13-devkit-temperature'
python -X utf8 "$kitCase/verify.py"
python -X utf8 "$kitCase/verify.py" --full
python -X utf8 "$kitCase/workflow.py" --output work/kit-flow-01
python -X utf8 -m codesign_agent workflow serve work/kit-flow-01 --port 8765
```

基础命令用 Python 3.10+ 标准库，核对两版原生图元和铜线差异、BOM、坐标、回读、真实构建及 58 项仿真绑定资源。完整复核需要 Shapely 和 Node，Pillow 可额外生成 PNG（实测 Python 3.12.10 / Shapely 2.1.2 / Pillow 12.3.0 / Node 24.20.0），重算五份 CAM、配置修复和两版制造提案，执行两个 Node/WASM 测试。预期 exit 0，`retained_tracks=27`、`eco_drc_counts=[5,0]`、`production=blocked`；完整模式另有 `delta_mm2=0.489179597`。复核通过不表示重新执行了 EDA、目标编译、仿真服务或实板操作。

可选横向画布在 http://127.0.0.1:8765 ，按 Ctrl+C 停止。v1 为 0x48，v2 请求改版，v3～12 顺序导入 0x49 的证据与未完成项。时间为记录导入时间。

```powershell
python -X utf8 -m codesign_agent pcb-test "$kitEvidence/revision/pcb-test-manifest.json" --output work/kit-cam-01
python -X utf8 -m codesign_agent simulation check "$kitCase/ready/session.json" --output work/kit-user-01
python -X utf8 -m codesign_agent production check "$kitEvidence/manufacturing/review/review.json" --output work/kit-review-01
```

三条依次预期退出 0、1、1。第一条只是目标板名义几何与连接检查。后两条分别是缺少实际交互记录、制造未放行，不能改状态来凑全绿。需要收集反馈时由宿主使用 [simulation observe 和 workflow import-simulation](../../../docs/workflow-web.md) 归档，用户无需手写 JSON。

## 重新执行工程与编译

下面是新建本地工程、原生局部改版与构建的独立入口。生成或增量修改 PCB 需要 Shapely 和 Pillow。使用已配置系统器件库的嘉立创 EDA 专业版 4.1.126.e878aa07；先关闭正在编辑的同名工程，保留原件并选用独立工作环境。将示例路径换成本机实际路径。重新生成会产生不同 ID，不能照抄上面的文件名或沿用历史批准。

```powershell
$kitCli = 'D:/Embedded/software/LCEDA-Pro/lceda-pro.exe'
python -X utf8 -m codesign_agent generate "$kitCase/initial.json" --cli $kitCli --output work/kit-sch-01
python -X utf8 -m codesign_agent expansion-board "$kitCase/initial.json" --generated work/kit-sch-01 --cli $kitCli --output work/kit-board-01
$kitBase = (Get-ChildItem -LiteralPath work/kit-board-01/project -Filter *.eprj3).FullName
python -X utf8 -m codesign_agent revise "$kitCase/design.json" --baseline "$kitCase/initial.json" --project $kitBase --cli $kitCli --pcb --output work/kit-rev-01
```

`expansion-board` 只接受核对过的扩展板设计；`revise --pcb` 只处理本例 0x48 → 0x49 的单一地址变更。若只要固件工程，用 `expansion-firmware`。要编译可直接用 `expansion-build`，它也会另存源文件：

```powershell
$kitHw = "$kitEvidence/revision"
$kitPython = 'work/firmware-tooling/venv/Scripts/python.exe'
$kitCore = 'work/firmware-tooling/pio-core'
python -X utf8 -m codesign_agent expansion-firmware "$kitCase/design.json" --hardware $kitHw --output work/kit-src-01
python -X utf8 -m codesign_agent expansion-build "$kitCase/design.json" --hardware $kitHw --pio-python $kitPython --pio-core $kitCore --output work/kit-app-01
python -X utf8 -m codesign_agent expansion-simulation "$kitCase/design.json" --hardware $kitHw --source work/kit-app-01/firmware --build work/kit-app-01/build-proof --output work/kit-test-01
python -X utf8 "$kitCase/manufacturing.py" --before "$kitEvidence/initial" --after $kitHw --output work/kit-mfg-01
```

这里默认使用归档原板和改版。若重新生成，须同步换成同一项目的两版目录。需要 PlatformIO 预装 espressif32 6.10.0、ESP-IDF 5.4.0、Xtensa 14.2.0+20241119 等，Windows 长路径会临时使用未占用的 V:、W:，构建后核对并卸载本次映射。重新链接可能改变地址、字节和指纹；每次以新镜像及新验收包为准。此固件只实现本例确认的采样、故障和恢复行为，不处理任意参考源码。

```powershell
python -X utf8 "$kitCase/check_model.py" --gcc 'D:/Embedded/software/RedPanda-Cpp/mingw64/bin/gcc.exe' --wasi-sdk 'work/wokwi-tooling/wasi-sdk-25.0-x86_64-windows' --output work/kit-wasm-01
```

上条需本机 GCC、WASI SDK 25 与 Node。GCC 测试 65,536 帧，C 编译出 3 份 WASM，Node 直接运行传感器和两个驱动探针，检查四种配对。不是 ESP32 执行或 Wokwi 实跑。[验证记录与边界](../../../docs/verification/2026-12-13-devkit-temperature.md)。
