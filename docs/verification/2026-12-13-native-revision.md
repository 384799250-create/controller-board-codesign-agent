# 0.14 · 嘉立创 EDA 原生工程增量改版

2026-12-13，Codex / OpenAI GPT-6，Windows、嘉立创 EDA 专业版 4.1.126.e878aa07（HALF_OFFLINE）、Python 3.12.10、Node 24.20.0、Shapely 2.1.2。接续 [0.13](2026-12-13-consistency.md)，按[复评提出的改版案例](2026-12-12-reassessment.md)实际执行。用于嘉立创比赛项目的技术验证；未宣称报名、获奖或审核通过。

**输入**：宿主在历史 N8R8 四路工程副本上用嘉立创原生 API 添加 `TEST NOTE / HOLD J2 ORDER / REV A`，并锁定 PCB 的 J2 位置，作为模拟既有人工编辑的测试夹具。不是用户签字。要求保留 J2 器件、位置和外部四路针序，只互换内部 GPIO4 与 GPIO6，固件随之更新，重新验收。未重建工程、未改历史原件。该例的参考应用已获改副本许可；生成、参考、修改三个开关不合并。

- [原生改版前工程](../../artifacts/behavior/2026-12-13-native-revision/source-project) · [新版嘉立创原生可编辑工程](../../artifacts/behavior/2026-12-13-native-revision/project) · [新版原理图](../../artifacts/behavior/2026-12-13-native-revision/exports/schematic.png) · [目标板铜层图](../../examples/behavior/native-revision/ready/project/board-test/target-pcb.png)
- [原始与摘要证据](../../artifacts/behavior/2026-12-13-native-revision) · [实际固件和用户操作入口](../../examples/behavior/native-revision/README.md) · [生产审核状态](../../artifacts/behavior/2026-12-13-native-revision/manufacturing/review/production-report.md)

## 复核或实际操作

从完整仓库根执行。静态复核不依赖在线服务或嘉立创；便携包在 runtime 目录可执行第一条 verify.py，完整 CAM 复算仅仓库、需要 Shapely。所有输出目录均须事先不存在。

```powershell
$case = 'examples/behavior/native-revision'
$arc = 'artifacts/behavior/2026-12-13-native-revision'
$base = 'examples/behavior/mixed-controller/design.json'
python -X utf8 "$case/verify.py"
python -X utf8 "$case/verify.py" --full
python -X utf8 "$case/firmware/sync_contract.py" --baseline $base --hardware-output $arc --sdkconfig "$arc/build/compiled/sdkconfig.resolved.txt"
node "$case/ready/project/test-model.cjs"
python -X utf8 -m codesign_agent simulation check "$case/ready/session.json" --output work/recheck-014-sim
python -X utf8 -m codesign_agent production check "$arc/manufacturing/review/review.json" --output work/recheck-014-prod
```

前四项应退出 0。后两项应退出 1，分别表示尚缺用户与物理覆盖、制造审核未完成。verify 只重算已有文件，不是再次打开嘉立创或运行网页。0.14 便携包保留定向复核材料，完整制造历史和原始构建输出以仓库为准。

如需独立复做，以下两条会实际打开新的**工程副本**。关闭源工程，使用已验证 Windows 专业版 CLI，保持原始目录结构。默认只改原理图；第二条明确包含 PCB。未识别文件、工程身份、其他布局、锁定待改图元、分支歧义或用户定制 J2 说明需另行处理，不擅自删除、解锁或改写。

```powershell
$client = 'D:/Embedded/software/LCEDA-Pro/lceda-pro.exe'
$source = "$arc/source-project/Codesign-mixed_hw-c574713f34.eprj3"
python -X utf8 -m codesign_agent revise "$case/design.json" --baseline $base --project $source --cli $client --output work/only-sch-01
python -X utf8 -m codesign_agent revise "$case/design.json" --baseline $base --project $source --cli $client --output work/board-01 --pcb
```

只改图实测 18 次调用、2 个会话，PCB 原字节不变，返回 schematic_revised_pcb_stale。整板分支实测 28 次调用、3 个自有会话关闭，返回 board_revised；原工程 9 文件哈希均未变化。保存元数据和新线 ID 可能不同，须重算；不能用归档的通过记录覆盖新运行。cli-steps.json 记录实际命令和响应哈希，readback 文件是选取的响应字段，非完整录屏或身份认证。

## 结果和边界

| 核对项 | 实际结果 |
| --- | --- |
| 外部约束 | J2 为 PZ254V-11-04P / C492403，位置锁定 (1000, −900) mil、ID fa05847d0ca009b8，针序与 R3～R6 不变。J3.3/4 为 TX43/RX44，115200。 |
| 原理图 | 通过 U1 引脚几何找到 2 条唯一短线，按原 ID 修改网络并更新 J2 说明。批注 82bf0f3143721d27 保留在 (140, 695)。重开 DRC 无违规；格式 0 错误、1 警告（COMPANION_MISSING）、1 信息（REF_UNVERIFIABLE）。 |
| PCB | 只做 importChanges 后出现 **6 项违规**，原走线还连向旧网。改版器仅在确认的布局上删除 6 条线，补 5 条顶层 10 mil 线，保留其余 183 条；重铺两层、保存、重开，8 组 DRC 无违规和失败。格式 0 错误、0 警告、1 信息。 |
| 编辑器回读 | 原板原生 189 段、重开 185；新板原生 188、重开 184。4.1.126 未列出 R3～R6 焊盘内各 0.1 mil 的线段。保存真实 API 回读，逐段检查限定例外，见 [PCB 测试](../pcb-testing.md)。 |
| 制造文件 | 50.8 × 45.72 mm，13 器件、79 焊盘、58 过孔。独立 CAM 验证 10 网、50 个有网接触点与 70 个镀通孔的连通、隔离和孔注册。原生 BOM 和 CPL 前后逐字节相同。 |
| 固件 | PlatformIO / ESP-IDF 5.4 真实构建，主机 C 正负向测试与 SDK 核对通过。源与前版的 12 个构建文件仅 CMakeLists.txt、board_config.h 不同。ELF 中 output_pins 地址 0x3c026178，应用 BIN 同址数据为 6、5、4、7。ROM 头 DIO 80 MHz，SDK QIO、8 MiB Flash、8 MiB Octal PSRAM。 |
| 拒绝案例 | 真实 CLI 进入 EDA 前拦下 UART GPIO17、J2 外部换序、未验证走线和原目录输出。旧网表同步拒绝；测试另核对解锁、改线、错误 BOM/CPL、旧 ELF/BIN、分区、灯位及重算哈希的错误输入。 |

合并镜像按 0、0x8000、0x10000 放置引导、分区与应用，共 283008 字节。没有访问串口。重建测试台命令如下；重建不会导入旧观察，须先比对候选身份。操作说明与网页每次重载 BIN 的方法见[案例首页](../../examples/behavior/native-revision/README.md)。

```powershell
python -X utf8 examples/behavior/mixed-controller/pcb-test/prepare.py --artifacts $arc --build "$arc/build" --source "$case/firmware" --output work/new-bench-01
python -X utf8 -m codesign_agent simulation prepare work/new-bench-01/candidate.json --output work/new-sim-01
```

**实际网页**：Edge 未保存临时项目，传入改版图、UART 仪器 C/芯片定义和合并 BIN。8/8 自动向量、重新传入 BIN 后手动四灯逐亮、查询与清零、独立 5 秒失联熄灯通过。普通网页重启误载模板另存失败样本。实际运行的 57 文件候选在本机重建一致：`5850d0507c1239c0ff881f7a522648874475436638e829b04c1bb9a61b061643`。网页控制台文本为可见内容转录；本地 WASI SDK 25 C→WASM 后 Node 独立 8 正向、6 手动、5 类异常，未验证网页和本地 WASM 字节相同。CLI lint 无错误、1 条载体提示，CLI 云运行无凭据未执行。Wokwi 只模拟数字部分。没有用户反馈，用户 pending；C1～C3 瞬态、电源、负载、热、RF 缺口仍需验证。

**制造审核**：按旧版 1-up 范围以新版 CAM 重新生成 80 × 88 mm 载框工程提案。重算 70 PTH、4 NPTH、6 桥、3 MARK、天线额外退让约 15.918 mm。顶层铜相对旧版有效差异 9.353827 mm²，底层铜、阻焊、钢网、丝印（浮点面积误差低于 1e−7 mm²）、板框和孔位无有效几何变化。载框是独立 CAM 提案，未做载框 EDA 或厂审。C15850、C14663、C15849、C492403、C25804、C2913201 共 6 类 13 件；本地用原目录观察核对 MPN，未重新在线匹配或核库存。新审核绑定 15 文件、10 SMD + 3 THT，沿用问题 D01～D04 和锁定，不继承批准，含本地复核及候选阶段共 **10 项阻断**。单板几何通过不自动批准制造。没有供应商通信、下单、烧录或实板操作。

**软件复核**：272 项 Python、13 项 Node 通过，复评反例重放通过。Shapely 2.1.2 提示旧 resolution 参数弃用。已安装 Skill 0.7 保留。可复现主张仅限此板及这一路径，其他产品需独立适配。
