# 硬件组合与网页流程

先从实际硬件/产品约束比较开发板+扩展板、模组+底板、裸芯片+主板，阅读便携包`runtime/docs/hardware-delivery.md`（源码`docs/hardware-delivery.md`）。不要默认重做已有主控；准确板卡型号/硬件版本、电源/接口占用和装配条件要有来源。嘉立创原生工程覆盖实际自设计部分，采购板/模组不能冒充自己设计；固件生成/参考/修改许可独立。现有ESP32模组生成器不自动支持另外两类硬件。

网页是可选本地项目界面，读`runtime/docs/workflow-web.md`。由宿主整理manifest和真实阶段证据，`workflow prepare/check/record/serve`。用户只操作流程、修改说明和选择影响领域，不手写JSON。真实案例种子`runtime/examples/workflow-project/ready`先复制到用户项目再启动；不要改历史种子或0.10工程来制造新通过。

阶段状态与产物从实际记录呈现，保留用户pending、工厂/实板待办。调整前面阶段创建新版本；按引脚/供电/机械/固件/需求的显式影响分析标stale，旧证据仍保留。修改请求不等于已改工程，宿主须继续读请求、执行已有changes/EDA/编译/仿真/制造验证并导入证据。新上游结果使依赖的旧完成结果失效，不用网页自报代替工具执行。

用户/工厂/实板分别导入真实反馈/回复/测量，不能由Agent自测代签。生成新固件与已有可运行固件分别表达；仅硬件不强制新代码，有现成可运行固件也可测试。无自设计PCB可跳过PCB/制造但保留实物集成验证。网页只绑定本机回环，不发布云站，不另配模型服务或隐式安装新Skill。

0.13：新工作流用 v0.2，mixed-controller 演示优先用 runtime/examples/workflow-project/prepare_mixed.py --output 新目录 从已有 session 重算。宿主通过 workflow import-simulation 读已核对的快照；没有对应真实观察不导入。提交改版时使用实际基线，明确目标板与接口测试的区别，按影响重做证据。

0.14：在完整仓库根执行 `python -X utf8 examples/behavior/native-revision/workflow.py --artifacts artifacts/behavior/2026-12-13-native-revision --output work/native-flow-01` 将真实改版证据重放成 12 个历史版本。另有独立的流程快照可配套便携包查看。新版本 J2 保持锁定，内部 GPIO 改为 6/5/4/7；Agent 数字自测通过、用户待反馈，制造和交付仍阻断，实板未测。

0.15：在仓库根或便携包 runtime 执行 `python -X utf8 examples/behavior/devkit-temperature/workflow.py --output work/kit-flow-01`。v1 是 0x48，v2 请求换地址，v3～12 导入当版结果。顶部定位待办，旧版只读。检查准确采购板版本、原生 PCB 和当版镜像后再记录；缺少 Wokwi 实跑时 Agent 受阻，用户 pending。

0.17～0.18：按[工具入口](tooling.md)导入本版局部电路和测点计划。使用跳转阶段定位“测点与验收计划”，按排针查看实际位置、同网端点和对应压力工况。只改方法标记计划、实板与交付待复核；板、适用镜像或送审 IPC 变更后必须重新核验。未导入的历史版不展示新版计划。

0.19：在有采样记录的版本点“查看波形与测点读数”。按实际来源解释，不将回放标为仪器。换板、换计划或适用镜像后，旧记录仅在历史查看；单独换电路工况保留适用的仪器记录。新仪器声明要求复核已完成的实板与交付结论。
