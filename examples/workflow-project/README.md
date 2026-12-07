# 工程流程真实记录种子

`ready`来自mixed-controller已归档模组底板案例，未新增EDA/编译/批准。完整工程与固件见同包`runtime/examples/behavior/mixed-controller/pcb-test/ready/project`，保留原生工程子目录。不要单独使用下载的eprj3索引文件。

先整体复制`ready`到自己的项目目录，再调用：

```text
python <skill>/scripts/run_tool.py workflow serve <复制后的目录> --port 8765
```

用户点击流程即可看阶段/证据/阻塞和历史；方案选择支持三种硬件组合、是否做PCB、三个固件独立约定及已有可运行固件状态。修改请求保存版本并标复验，不自动修改原工程。宿主继续实际操作后用workflow record导入结果。详见runtime/docs/workflow-web.md。

本例用户pending、工厂D01～D04 open、实板未做、整板物理仿真未完成。其他两种形式只有配置/流程测试，不能继承本例原理图/PCB通过。宿主可用prepare_mixed.py从随包来源在新目录重建本例工作流，不要求用户自己写清单。
