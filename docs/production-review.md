# 制造审核意见到生产文件定版

这部分衔接“制造资料准备 → 工厂工程审核 → 修订复验/生产定版”。宿主读取真实回复、生产稿和约定检查结果，由Agent整理工具输入，用户无需填写JSON。新工具检查文件字节、BOM/CPL、版本绑定与审核记录是否完整，不替代工程判断，也不能证明回复来自真实工厂。不会联络工厂、上传、下单、付款或操作设备。

## 三个入口

```text
python <skill>/scripts/run_tool.py production prepare <candidate.json> --output <new-review-dir>
python <skill>/scripts/run_tool.py production prepare <new-candidate.json> --baseline <previous-review-dir>/review.json --output <new-review-dir>
python <skill>/scripts/run_tool.py production check <review-dir>/review.json --output <new-check-dir>
python <skill>/scripts/run_tool.py production freeze <review-dir>/review.json --output <new-snapshot-dir>
```

prepare成功建立待审核快照返回0，不表示已通过生产审核；check/freeze记录仍有缺口返回1，结构/文件哈希错误或输出已存在返回2。所有输出目录须新建。freeze被阻断时只产生报告，不产生生产ZIP。无缺口时复制准确文件及证据、重新核对哈希、生成清单与ZIP；ZIP中不隐式改坐标、不重写BOM、不替换孔文件。可将snapshot中的review-record.json再次交给check，路径相对快照目录，移动整个目录后仍可复核。

定版是可追溯文件快照。当前真实案例仍为engineering_review阶段，工厂回复/最终生产稿未收到，不能用工具封成正式投产包。量产还需要样板/试产/可靠性验证；本工具没有把它们标成已完成。

## 候选清单（宿主生成）

候选版本candidate_version=0.1。字段：purpose（actual或test_fixture）、project_id、revision、stage（engineering_review或production_candidate）、scope、coordinate_frame、part_locks、files、issues。

- scope分别声明assembly、panel、programming。裸PCB不强制固件/BOM/CPL；PCBA需要规范化BOM和贴装坐标；承诺工厂烧录才需要固件镜像和烧录确认。是否生成/参考/允许修改固件仍按原设计契约独立确定。
- files列出id、role、name、path、sha256。role可为fabrication（可多个Gerber/钻孔或压缩包）、bom、cpl_smd、cpl_tht、panel_drawing、firmware_image或additional。输入路径相对候选JSON，可明确引用既有资料；prepare复制到独立payload，之后check/freeze仅接受审核目录内部相对路径。拒绝ID/路径重复与Windows大小写冲突。
- 指纹包含项目、修订、范围、阶段、锁定/问题及每份文件的ID/角色/名字/哈希，路径变化不使同字节快照失效。修改文件后不能只刷新SHA延用旧批准；应建新候选。时间/批次数量/报价等如影响该次批准，由宿主纳入实际问题/文件，而不是依赖库存历史记录。
- part_locks按位号锁准确model/C编号，issues按id/问题/required_origin保留未解决工程问题。提供--baseline后不能删除/改写旧锁定或弱化旧问题；prepare会补回未列出的旧问题，所有审核项重置open。未提供基线不自动追踪历史。范围变化或锁定型号确需更换时，先按用户授权和新设计契约解决，不能用本工具自行绕过。

制造BOM的规范化输入保留表头，列顺序为Comment,Designator,Footprint,嘉立创元件编号。它用于本地比对，不是嘉立创BOM备料入口专用的无表头版本。逐位号展开，拒绝重复位号与非准确C编号。CPL列为Designator,Mid X,Mid Y,Layer,Rotation；数值单位mm，Layer=Top或Bottom。BOM中的THT必须有对应cpl_tht，不能将它们丢掉来凑10个SMD通过。DNP、多联板重命名或其他表格先由宿主保留原件并提供可复核的规范化映射，本版本不猜测其语义。

coordinate_frame显式声明unit=mm、view=top及translation_mm=[dx,dy]，用于减去原点偏移后比较。当前自动比对覆盖平移，不能推断整板旋转、镜像、底视或单位切换；宿主必须先核实实际导出约定，保留原始文件/映射并做相应方向检查。

## 审核证据与生产稿

prepare生成review.json及必需项：本地检查、工厂DFM、最终生产稿回读；按范围增加物料/贴装、载框/分板、工厂烧录；再加入原D01～D04等实际issues。

工厂回复/图片/PDF、生产图、真实检查日志保留原件。宿主读取后新增evidence：id、kind（factory/local/test_fixture）、内部path、sha256、source及实际excerpt。账户/订单私密信息不要为了公开案例而提交仓库，必要时保留私有原件并另作有来源的脱敏副本。网页文字、模糊“同意”或一封旧回复不能自动代替全部工艺结论。

每个check有open/changes_requested/rejected/accepted状态。accepted必须绑定当前candidate_sha256，并指明证据ID、审阅者、带时区时间及决定说明。工厂项需要factory来源证据，final_production_review和烧录项同时需要factory与local证据；本地日志不能代替工厂批准。工具只核查声明和文件绑定，不认证“factory”标签真伪或自动理解excerpt是否充分，宿主仍要实际核实。

收到生产稿后prepare新候选并提供实际基线。自动比较文件新增/删除/哈希，逐位号比较准确型号/C编号/封装以及归一后的X/Y、旋转、层面、SMD/THT组。位置容差为0.00001mm；原点平移抵消后无摆位差会单独显示frame改变。若全部位号出现未解释的一致偏移，报告unexplained_uniform_shift_mm，帮助发现重复加边。BOM或实际摆位变化会新增design_change_review，要求宿主核对真实需求/修改授权及重验依据。工厂调整钢网、内圆角、孔公差或桥位仍需实际几何/工程检查，文件diff不是这些检查的替代。

## 合成测试与实际状态

examples/production/fixture是明确标记的假制造数据，只演示工具。purpose=test_fixture即使记录填齐，也只生成test-fixture-snapshot.zip，清单release_eligible_from_records=false且含NOT FOR PRODUCTION；fixture证据不能用于actual候选。单元测试中的“通过”是软件分支覆盖，不是任何真实工厂批准。

当前mixed-controller实际候选将既有审阅CAM、6种准确料/13件BOM、SMD/THT坐标和载框图绑定；本地名义几何检查可如实引用，D01～D04/工厂DFM/生产稿/分板仍open。因此当前真实freeze必须被阻断，这也是验收的一部分。

## LM75B 扩展板单板提案（0.15）

[当前 0x49 审核记录](../artifacts/behavior/2026-12-13-devkit-temperature/manufacturing/review/production-report.md)与初版 0x48 分别绑定 9 个文件。两版原生 BOM 和坐标字节相同，顶层铜有效变化，旧批准不可继承。每板 4 SMD、1 THT；线束与成品板另行采购。K01～K04 涉及钢网外伸和丝印、孔与加工公差、是否拼板、物料和装配方向。连同 4 项待审和提案阶段共 9 项阻断。未发送工程审核，未生成生产定版。

0.20 的装配核对不改变原提案。两版丝印相同且改线时，投板前需要版本标识或可追溯分批方案。钢网补偿和贴装方向须独立确认。
