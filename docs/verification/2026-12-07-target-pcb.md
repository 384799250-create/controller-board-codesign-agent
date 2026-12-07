# 嘉立创生成PCB：目标板检查与数字行为验证

日期：2026-12-07（北京时间）。源码基点80e9a4190c58a3eb36645428bd5db15148cb8588。本轮接续用户已授权开发，用户明确要求测试嘉立创EDA生成的PCB。此前0.9通用开发板的固件演示不足以覆盖这一目标。本轮实现以下有限检查，**完整整板电气/物理仿真仍未实现**。

项目继续用于嘉立创比赛，硬件主交付为嘉立创EDA原生可编辑工程，保留原生BOM、准确立创C编号、PCB/制造和工程审核主链。不是已报名或赛事审核通过的声明。跨主控与固件生成/源码参考/修改三个独立选项保持，无子Agent、无新仓库、无强换器件。

## 实际被测文件

沿用mixed-controller真实N8R8原生工程/已有构建，不重新设计另一块板。U1 C2913201，锁定J2 C492403，GPIO4～7输出，UART43/44。原生PCB及CAM未修改。

| 文件 | SHA256 |
| --- | --- |
| PCB2.epcb2 | 2f4adc7a674a94bd20fefbdf79c7f7b05f3ab72ed4c71451a4c1a0ea95cad7f2 |
| final-readback.json | e16e41115344023b03a5c5e994abb472c6e1656dccd7ba4ba48121c28e0206d8 |
| PCB netlist.enet | 677626a5b585211b45dd495c91fc8df2a57b8b9acfd3ed082e37f9a986cb27eb |
| fabrication.zip | d03260ce6c8e5278da7c937b33f55f6f663fc2f841a8fb31da8aef517ae48be0 |
| gerber.zip | 2e6af47a1107744ef1eee8830a660ed7e27f86719464414cd5d00cfc714d3651 |
| application BIN（未修改） | b62cef47e0484ab28136852316df3a42278f5dc0413e168391083406335d13df |

回读使用189线段的final-readback，旧185线段reopened-readback被负向测试拒绝。原生PCB网表U1脚名为空，数字映射以原理图导出中的IO4～7/TXD0/RXD0来源核对，不猜空别名。

## 本轮执行结果

1. 新`pcb-test`适配器直接解码4.1.126原生器件/封装焊盘/PAD_NET/铜线/过孔/板框/铺铜定义，与真实回读及PCB网表交叉核对：13器件、79焊盘、189铜线段、58via、50.8×45.72mm。报告来源仍由宿主负责，哈希不能认证外部来源真实性。
2. 重新执行原独立Gerber几何算法，实际重构铜区union和镀铜孔图：10网、50有网物理接触点、70孔（58via+12排针孔）的导通/隔离/孔注册通过。不是只读取历史passed。既有8组零违规DRC与原生一致性复核，**本轮没有新运行嘉立创EDA DRC**。
3. 从实际PCB网表核对R/C值和连接，再进行理想无源网络计算：R1=10k/C3=1µF，τ=10ms、t90≈23.026ms；四个10k下拉在理想3.3V时每路0.33mA。假设无漏电/容差/寄生、理想源，不是SPICE或实际供电/EN门限验证，不判电气合格。
4. 静态SVG/PNG采用实际制造铜层和焊盘坐标，Agent已查看。图用于核对目标板/接插件，不当成物理仿真或交互PCB界面。
5. 按真实PCB网络生成Wokwi接线，R1～R6实际10k加入，J3 UART仪器、J2四路探针；MCU carrier仅承载N8R8固件执行，其USB/稳压器不属于目标板。C1～C3瞬态明确未覆盖。
6. 新接线/模型C/定义/merged BIN上传至未保存Wokwi网页工程实际执行：READY0000、PSRAM8388608，8/8 UART/GPIO向量（含错误SET5与GET不续租超时）通过；手动四路累加1000/1100/1110/1111、QUERY1111、CLEAR0000、独立SET2后TIMEOUT0000再QUERY0000通过。最后仿真时钟01:15.974暂停，未公开保存/分享。证据为页面Chips Console规范化转录，不是用户反馈。
7. 最终schema/PCB报告与运行前不同，归档前逐字节比较diagram、BIN、C/JSON、ELF和本地WASM：运行输入一致才关联本轮新观察。没有继承旧0.9观察。网页重编译C，**未捕获服务端WASM，不声明其与本地WASM字节相同**。本地WASM独立Node正负向测试再次通过（不是Wokwi运行）。

最终快照：`examples/behavior/mixed-controller/pcb-test/ready`。指纹`aea2068eb052c4e85185d8df817289af552eadad24463cafa2d6443ca14f40f4`。Agent passed，用户pending，C1～C3未覆盖，PCB定稿标志false。工厂批准/实板未更新。

## 实际检查与复现

```text
python examples/behavior/mixed-controller/pcb-test/prepare.py --artifacts artifacts/behavior/2026-12-06-mixed-controller --output work/pcb-target-final-01
python -m codesign_agent simulation prepare work/pcb-target-final-01/candidate.json --output work/pcb-target-final-session-01
python -m codesign_agent simulation observe work/pcb-target-final-session-01/session.json --observation artifacts/behavior/2026-12-07-target-pcb/agent-observation.json --output examples/behavior/mixed-controller/pcb-test/ready
python -m unittest discover -s tests -v
node --test tests/test_eda_library.cjs tests/test_runtime_match.cjs
node examples/behavior/mixed-controller/pcb-test/ready/project/test-model.cjs
```

prepare成功exit0；observe/check记录有效但未完整exit1（用户pending/未覆盖），不是错误。全部226项Python、13项JS通过；25项目标PCB测试包含原生物理pad/器件/铜线/孔/板框/铺铜错误、旧回读、R/C值与拓扑、MCU端点别名、实际电阻遗漏/改值、Gerber真实加铜桥/删走线（刷新hash仍失败）。便携包测试在仓库外实际执行目标PCB/CAM重算，返回0，仅证明该有限检查。Skill结构校验通过。

进一步的阶段命令/版本/退出码见`artifacts/behavior/2026-12-07-target-pcb/check-receipt.json`；回归原始输出、页面转录及runtime-input-comparison同目录。CLI云运行仍因缺WOKWI_CLI_TOKEN未做，已用网页实际运行，无许可购买。中间文件名错误/草稿措辞修正记录保留在development-notes，历史0.9产物未改写。

## 保留的缺口与交付

Wokwi不能直接导入eprj3/epcb2模拟完整PCB。本轮是“目标PCB/CAM实检 + 对应数字行为 + 理想电路计算”，没有经验证的ESP32-S3模组完整混合信号/布局寄生模型。电源爬升/EN/BOOT实际波形、带载输出、电容瞬态、寄生、RF、热、加工/焊接/实板仍需相应模型或实测。不能以测试表或静态图冒充执行结果。

原工厂D01～D04仍open，用户未反馈，不产生制造放行/实板通过。未下单付款、烧录、供应商通信、公开Wokwi工程或社区模型提交。源便携包0.10，本机安装仍0.7/227项，未隐式升级。完整阶段检查后统一提交推送，最终包与仓库外重开回执另交付。
