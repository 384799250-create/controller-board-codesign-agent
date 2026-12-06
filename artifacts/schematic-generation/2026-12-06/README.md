# 原理图生成执行证据

- `final-gpio4/`：GPIO4/5 的实际生成、导出、严格 DRC/格式检查和重开结果。
- `final-gpio6/`：改用 GPIO6/5 后重新生成的实际结果。
- `change-comparison.json`：从两个实际报告比较全部网络所得的差异，不是预置成功输出。
- `python-tests.txt` / `js-tests.txt`：真实测试输出。
- `failures/`：C 编号查询歧义、C2 Name 属性警告、U1 Name 属性警告的原始失败证据。
- `sources/`：只读库发现快照及 C2 属性诊断；官方资料链接/版本/摘要哈希在器件目录中。
- `stage-sha256.json`：最终代码及证据文件的内容摘要（不包含清单自身）。
- `sessions-after.json`：结束时 CLI 会话清单，检查没有遗留本阶段创建的会话。

各运行目录的 `project/` 是完整文件夹工程，打开其中 `.eprj3`，查看报告 `schematic_name` 指定的原理图。BOM 是该版本 EDA 导出的制表符内容；PNG 是真实导出。`evidence/` 中的命令路径是执行当时的本机位置，工程副本不依赖这些命令路径。

详情见[验证报告](../../../docs/verification/2026-12-06-schematic-generation.md)。仅原理图接口原型，PCB/固件编译/实板未执行。
