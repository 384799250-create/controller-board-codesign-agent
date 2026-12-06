# 设计版本比较与基线锁定

v0.2详细规格的locked_components原本只校验引用。changes新增前后版本比较，validate/plan/generate可用--baseline在其他门禁/EDA操作前执行相同检查；不带基线的旧调用保持原行为，不宣称自动发现历史或全局强制锁定。

```powershell
python -m codesign_agent changes new.json --baseline previous.json --output work/new-change-report
python -m codesign_agent validate new.json --baseline previous.json --output work/new-validation
python -m codesign_agent plan hardware-new.json --baseline hardware-previous.json --output work/new-plan
python -m codesign_agent generate hardware-new.json --baseline hardware-previous.json --cli <existing-cli> --output work/new-engineering
```

宿主从用户变更请求整理候选，基线必须是实际前一版本，不能把候选传两次来冒充保护。两份规格先通过现有一致性检查，v0.1不自动迁移。输入原字节SHA256随change-report保存；报告不授予修改源码或更换器件的权限。

锁定保护组件ID、角色与解析model_fact后的准确型号，覆盖同一事实值改变和替换事实引用；候选不能移除前版锁定声明、删/改ID来解锁。同型号引用另一个事实可以通过，允许根据已约定任务重新接线；锁定不是冻结全部网络、预算与外部事实。电压/资源/器件范围等仍需原门禁。报告不提供force解锁；确需换锁定器件时，宿主先记录对应明确设计决定和新基线，不改写历史。

报告比较来源/事实/器件/供电/引脚/网络/功能、工作选项及解析后的共享绑定，忽略集合顺序变化。列出受影响功能和需重做的规格/接口、工程回读/DRC/格式/重开及按固件选项安排的源码/测试/构建/一致性任务。事实与供电等依赖采用保守失效范围；它只列任务，不能将任务存在当作已完成或继承旧工程通过结果。

状态：change_ready表示声明和基线锁定允许继续；unchanged表示未发现语义字段差异；blocked表示停止。changes退出0/1，非法文件或输出已存在退出2。阻断时只写change-report.json/md，不调用EDA、生成计划或固件。通过时plan/generate/validate的输出保留对应比较报告；后续EDA失败保留失败报告及变更依据。

硬件子任务与固件总任务分别比较各自实际基线，保留全部共享电路与绑定。当前工程以新目录重生成为主，未实现任意手工工程、PCB或固件无损增量编辑。GPIO头文件同步脚本是change-sync案例工具，不是通用驱动生成器；任意源码的语义修改仍由宿主完成并实际验证。

本例见examples/behavior/change-sync：N16R8等锁定器件不变，通道1 GPIO4→6，通道3 GPIO6→4，接插件通道位置不变；固件版本0.2.1。原版源码/工程/BIN及上游原件保留，PCB/实板未执行。
