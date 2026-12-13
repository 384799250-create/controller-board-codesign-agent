# 制造审核记录检查

状态：blocked
版本：mixed-r02-carrier-engineering-review
候选SHA256：a9752f9761e1bfc7069e1d36918a2c3342ba3d8f36c34668558b1c9f3f1d22f2

这是文件及审核记录的一致性检查；工厂回复真实性与工程判断由宿主核实，工具不执行订单或付款。

- local_verification: open
  Run and review the applicable local geometry/electrical/format checks for these exact files.
- factory_dfm: open
  Read the factory engineering/DFM approval for these exact production files.
- final_production_review: open
  Read the returned production drawing and independently reconcile files/BOM/CPL/origin/pin-1.
- materials_placement: open
  Confirm exact parts, assembly groups, supply rotation, soldering/MSL/reflow and THT handling.
- panel_process: open
  Confirm panel/rail/MARK/tooling, antenna window, cutter radii, support and final depaneling.
- issue_D01: open
  确认原Ø1.10002mm镀铜孔的成品孔解释、公差及C492403针脚装配；不得静默改孔。
- issue_D02: open
  确认16热孔/9段底焊盘的盖油或填塞、钢网开窗厚度、MSL3单次回流与底焊盘检验方案。
- issue_D03: open
  确认80×88mm/8mm工艺边载框、6实心桥的刀具/内圆角补偿、承托/夹持/分板及天线窗口，回传生产稿。
- issue_D04: open
  确认6种准确料号/C编号、13件/10SMD+3THT分工、U1物理1脚与顶视贴装/供料方向及坐标基准。
- candidate_stage: Engineering review files are not a final production candidate
  Prepare actual final factory production files as a new candidate; repeat affected checks.

文件变更9，BOM变更0，归一坐标变更0。
未解释的整体偏移：None

## 范围
- Checks hashes, normalized BOM/CPL and recorded review completeness; does not authenticate a supplier or interpret raw engineering evidence.
- The host must read the cited replies/drawings and run the applicable checks; accepted records alone do not prove manufacturability.
- Only the supplied baseline is protected. This tool does not discover prior revisions or grant design-change, communication, ordering or payment permission.
- PCB/PCBA trial release records do not imply physical verification or mass-production qualification.
