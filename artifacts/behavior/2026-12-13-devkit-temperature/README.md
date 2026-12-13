# 嘉立创 EDA 温度扩展板｜证据索引

**当前交付是 revision（0x49）与 app49**，在 [案例入口](../../../examples/behavior/devkit-temperature/README.md) 打开完整工程、接线、构建和验收资料。原理图 Schematic1 → P1，板为 PCB2，不能单独拷贝 .eprj3。开发板和四线线束在扩展板 BOM 之外。本例为宿主自拟基准，不代表用户库存或实板测试。

| 目录 | 用途 |
| --- | --- |
| sources.json、library | 资料 URL、版本和原件摘要，按真实库查询核对器件、封装与引脚。保留首次检索出错的记录；未用模组编号代替开发板采购编号 |
| schematic、hardware-only-75mm | 初版和 75 mm 仅硬件变体，两次分别 46 次真实嘉立创 CLI 调用。后者有只读参考，不生成固件 |
| draft | 早期 PCB 尝试。C1 外框与 U1 过近，圆孔零值与编辑器空值有差异；不是交付板 |
| initial | 正式 0x48。editor-project 是格式检查前原始保存，config-repair.json 记录已核对的 5 处配置补全，project 为重开复核版。pcb-check 等是后来独立复核，未反写历史报告 |
| revision | 第一次在原板副本上改为 0x49，保留 ECO 违规、局部布线、重开和 CAM。原报告要求重编译，后续编译记录在 app49。change-report 为当时策略；当前重验清单在 checks/current-change.json |
| reproduction | board03 保留反向保存线段导致的原始误拒，board04 为新建通过的独立 0x48 板，revision02 为基于 board04 的第二次实际改版，仅保留必要 PCB 输入、回读与差异，不是完整工程。build49 是新命令重新链接的摘要，不能与 app49 混搭 |
| app48、app49 | 对应源码、实际 ESP-IDF 构建和合并镜像。保留目标二进制原字节（可能包含编译路径），构建记录省略本机解释器与盘符映射并保留原始记录摘要 |
| checks、web | 主机驱动、C→WASM、独立模型与交叉配对、官方离线 lint、未完成的网页运行说明；web 仅为本地工作流截图，不是 Wokwi 结果 |
| manufacturing | 初版与新版嘉立创工程审核提案、原生 BOM/CPL、投板资料和实际 CAM 差异。9 项阻断，不是批准生产稿 |

证据索引记录必要调用及响应摘要，不分发完整命令、会话和工具链。SHA256.json 覆盖除清单自身外的归档文件；portable 列出可移动 Skill 带的子集。完整仓库保留试验和额外图像，便携包可重放相同工程检查。摘要用于核对字节，不能代替第三方签署。

在仓库根或便携包 runtime 执行 `python -X utf8 examples/behavior/devkit-temperature/verify.py --full`。详见[验证范围](../../../docs/verification/2026-12-13-devkit-temperature.md)。用户未反馈，Wokwi 运行未确认，未送厂、未实测。
