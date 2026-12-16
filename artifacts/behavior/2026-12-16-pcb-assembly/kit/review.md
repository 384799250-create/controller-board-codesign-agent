# 嘉立创 EDA 原生工程 · 装配复核

**本地几何与物料核对完成，工艺待确认，未放行。** 本记录不签发工程审核、供料角、库存、实测或实板结论。

- 工程 kit_temp · PCB db4572c840d5a419 · 8554eb4a6bf1cb19af7c5c59c925282f25da1dda0950c37b57449d177b8829c9
- 送审稿 kit-lm75b-49-single · 13939c23d8312ae1bcc5daf4ff6f6f66b8c07d60318ee97e543f69bdf1053735
- 顶视，单位 mm；原点平移 (0, 0)，不旋转、不镜像。1 脚为原生物理焊盘，送审 1 脚坐标按平移推算，不是厂方贴装机数据。
- 原生 BOM 4 组，5 件，4 SMD + 1 THT；CPL 单轴最大偏差 0.000364 mm。
- 18 个实体焊盘，顶面 18 个阻焊开窗，14 个钢网开口，其中 4 个来自独立 FILL。
- 钢网最大轮廓偏差 0.000004884 mm，阻焊 0.000006300 mm。导出舍入界限不代表工厂公差。
- 装配复核 53c000d8e3baa329342c3f4e99106e87b1cd21c4939f96375acf11a9297480f6

## 本地发现

- 4 个钢网开口超出阻焊开窗，需核对印刷与补偿：R1.1、R1.2、R2.1、R2.2。
- 4 个钢网开口超出实际顶铜，需核对印刷与补偿：R1.1、R1.2、R2.1、R2.2。
- 最近丝印到阻焊为 0.052195 mm（U1.1），需核对生产工艺。
- 两版铜层接线不同，丝印无法区分。投板前需确定版本标识或可追溯的分批管理方式。

## 旧版与当前送审稿的电气区别

- 基线 kit-lm75b-48-single · 9b7acd8b833dc5005b3a42df81589b3e43e56c60e61121c0eaf9a173b30b37f8
- 当前原生丝印：TEMP  /  LM75B / I2C / 3V3。上下丝印几何对称差 0.0 mm²。
- 从两版 CAM 铜和镀通孔追踪，沿用同一位号及坐标。仅追踪本例接口或地址跳线，不代表实板测量。
- U1.7：原连 J1.4 → 本版连 J1.1。
- 产品范围 .GTL：新增 0.1782064 mm²，移除 0.310973197 mm²。
- 产品范围 .GBL：新增 0.0 mm²，移除 0.0 mm²。

## 逐位号顶视核对（mm）

| 位号 | 型号 · 立创编号 | 分组 | 角度 | 单板原点 | 送审中心 | 单板 1 脚 | 1 脚网络 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | CC0603KRX7R9BB104 · C14663 | SMD | 180° | 7.62, 15.5321 | 7.62, 15.532 | 8.320024, 15.5321 | VDD33 |
| J1 | PZ254V-11-04P · C492403 | THT | 0° | 11.43, 3.175 | 11.43, 3.175 | 7.62, 3.175 | VDD33 |
| R1 | 0603WAF4701T5E · C23162 | SMD | 0° | 8.255, 6.477 | 8.255, 6.477 | 7.501636, 6.477 | VDD33 |
| R2 | 0603WAF4701T5E · C23162 | SMD | 180° | 15.875, 6.477 | 15.875, 6.477 | 16.628364, 6.477 | VDD33 |
| U1 | LM75BD,118 · C34565 | SMD | 0° | 12.7, 12.827 | 12.7, 12.827 | 10.795, 10.1219 | SDA |

## 钢网超出面积（mm²）

| 焊盘 | 来源 | 名义焊盘外 | 实际顶铜外 | 阻焊开窗外 |
| --- | --- | --- | --- | --- |
| R1.2 | FILL:e5 | 0.1072345 | 0.0847740 | 0.0315040 |
| R1.1 | FILL:e6 | 0.1072345 | 0.0926038 | 0.0315040 |
| R2.2 | FILL:e5 | 0.1072345 | 0.0847740 | 0.0315040 |
| R2.1 | FILL:e6 | 0.1072345 | 0.0713003 | 0.0315040 |

## 原送审稿未关闭事项

- local_verification：Run and review the applicable local geometry/electrical/format checks for these exact files.
- factory_dfm：Read the factory engineering/DFM approval for these exact production files.
- final_production_review：Read the returned production drawing and independently reconcile files/BOM/CPL/origin/pin-1.
- materials_placement：Confirm exact parts, assembly groups, supply rotation, soldering/MSL/reflow and THT handling.
- issue_K01：确认 R1/R2 四个钢网开口超出阻焊和铜的原因、印刷及补偿；复核最小丝印到阻焊间距约 0.052 mm。
- issue_K02：核实 1.10002 mm 排针孔的成品孔公差与方针对角、0.3048 mm 过孔工艺和阻焊覆盖。
- issue_K03：22.86 × 21.59 mm 单板是否需拼板、工艺边、MARK 及分板留量？若需要，另做载框并重算坐标。
- issue_K04：确认 SO8 供料方向、贴片 1 脚与排针方焊盘 1 脚；4 SMD 与 1 THT 是否分开装配，复核在线可供与可贴性。
- candidate_stage：Prepare actual final factory production files as a new candidate; repeat affected checks.
