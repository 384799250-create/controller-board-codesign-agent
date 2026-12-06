# 四路逻辑接口：自然语言到 EDA 的受限自执行案例

这是宿主自拟并实际执行的通用硬件基准，不是独立盲测，也不是用户已购产品。只覆盖 product_goal + hardware_only + 无参考固件。原始需求见 [request.md](request.md)，设计决定见 [design-notes.md](design-notes.md)。

宿主先保存自然语言文本，再组织 selection.json；比较后选择准确型号，写出新的 v0.2 design.json 和执行前的 acceptance.json；通过安装的 Skill 桥接完成 select/validate/plan/generate。JSON 由宿主组织，用户未手写。

## 实际结果

- ESP32-S3-WROOM-1-N16R8，真实库匹配 C2913202。
- 9 个器件、10 条网络、GPIO4/5/6/7 → J2.1/2/3/4。
- 新工程连接、严格原理图 DRC、关闭重开通过；交付目录的工程副本也已实际重开通过。
- 文件格式 0 error / 1 warning（缺省 CANVAS）/ 1 info（跨文档引用）。
- 未生成固件或产品 PCB，未执行编译或实板测试。

图页通用注释的 >=500mA 是模组最低供电能力；本例实际输入要求 >=600mA，500mA 是模组预留预算。图中使用全局网络标签连接，部分标签/脚号较密集，应结合接口表和网表阅读；不把 PNG 目视检查当电气证明。

## 复现

在仓库根目录使用新的输出目录执行：

```powershell
python skills/controller-board-codesign/scripts/run_tool.py select examples/behavior/logic-output-4/selection.json --output work/logic4-selection-new
python skills/controller-board-codesign/scripts/run_tool.py validate examples/behavior/logic-output-4/design.json --output work/logic4-validation-new
python skills/controller-board-codesign/scripts/run_tool.py generate examples/behavior/logic-output-4/design.json --selection examples/behavior/logic-output-4/selection.json --cli "D:/Embedded/software/LCEDA-Pro/lceda-pro.exe" --output work/logic4-generated-new
```

CLI 路径须按实际环境检测；仅验证 4.1.126.e878aa07 和当前范围，失败/超时先核实状态，不能盲目重放创建。重现本例不等于其他产品需求已验收。

本次已有输出的离线复核：

```powershell
python examples/behavior/logic-output-4/verify.py --artifacts artifacts/behavior/2026-12-06-logic-output-4
```

verify.py 是仓库/交付包的离线复核脚本，不是新的通用 EDA 或固件工具；当前 Skill 包不包含完整案例工程和此脚本。它对照预先写下的 acceptance.json，检查生成报告、原始导出网表、BOM、共享接口和重开响应；不启动 EDA，也不验证真实硬件。BOM 保留客户端原始 UTF-16 LE BOM + TSV 字节。原始资料、命令与失败记录在 artifacts/behavior/2026-12-06-logic-output-4 中保留。
