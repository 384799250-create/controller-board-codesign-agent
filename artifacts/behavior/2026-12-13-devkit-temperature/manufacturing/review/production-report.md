# 制造审核记录检查

状态：blocked
版本：kit-lm75b-49-single
候选SHA256：13939c23d8312ae1bcc5daf4ff6f6f66b8c07d60318ee97e543f69bdf1053735

这是文件及审核记录的一致性检查；工厂回复真实性与工程判断由宿主核实，工具不执行订单或付款。

- local_verification: open
  Run and review the applicable local geometry/electrical/format checks for these exact files.
- factory_dfm: open
  Read the factory engineering/DFM approval for these exact production files.
- final_production_review: open
  Read the returned production drawing and independently reconcile files/BOM/CPL/origin/pin-1.
- materials_placement: open
  Confirm exact parts, assembly groups, supply rotation, soldering/MSL/reflow and THT handling.
- issue_K01: open
  确认 R1/R2 四个钢网开口超出阻焊和铜的原因、印刷及补偿；复核最小丝印到阻焊间距约 0.052 mm。
- issue_K02: open
  核实 1.10002 mm 排针孔的成品孔公差与方针对角、0.3048 mm 过孔工艺和阻焊覆盖。
- issue_K03: open
  22.86 × 21.59 mm 单板是否需拼板、工艺边、MARK 及分板留量？若需要，另做载框并重算坐标。
- issue_K04: open
  确认 SO8 供料方向、贴片 1 脚与排针方焊盘 1 脚；4 SMD 与 1 THT 是否分开装配，复核在线可供与可贴性。
- candidate_stage: Engineering review files are not a final production candidate
  Prepare actual final factory production files as a new candidate; repeat affected checks.

文件变更4，BOM变更0，归一坐标变更0。
未解释的整体偏移：None

## 范围
- Checks hashes, normalized BOM/CPL and recorded review completeness; does not authenticate a supplier or interpret raw engineering evidence.
- The host must read the cited replies/drawings and run the applicable checks; accepted records alone do not prove manufacturability.
- Only the supplied baseline is protected. This tool does not discover prior revisions or grant design-change, communication, ordering or payment permission.
- PCB/PCBA trial release records do not imply physical verification or mass-production qualification.
