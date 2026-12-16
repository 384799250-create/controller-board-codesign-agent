# 嘉立创 PCB 装配复核

在仓库或便携包 runtime 根目录执行；把 kit 换为 en 可核对四路板，输出使用新目录。

```powershell
python -X utf8 examples/behavior/pcb-assembly/inspect_board.py kit --output work/kit-assembly
python -X utf8 -m codesign_agent assembly verify work/kit-assembly
```

如需导入已有工程，用 `workflow import-assembly FLOW --inspection work/kit-assembly --base-revision N`，N 为实际当前版本。再用 `workflow check-assembly FLOW` 重算。资料需包含同一 PCB 的制造审核提案。通用入口见 `python -m codesign_agent assembly inspect --help`，review.json 旁需有 production-report.json 及两版候选资料。

结果：review.md 供阅读；pads.csv 按实体焊盘列出材料、坐标、钢网及 IPC/飞针行；assembly.json 包含原始几何计算结果与简化显示路径；assembly-inputs.zip 供重放。遇到工艺待定状态不得依据复核成功放行生产。
