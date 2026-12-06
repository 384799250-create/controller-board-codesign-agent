# 基线锁定与软硬件需求变更同步验证

日期2026-12-06。源码基点6e956392f189c77c7735a29d75e296593f7714a8；宿主为当前Codex桌面聊天，模型族按会话身份GPT-6，精确变体未暴露，无子Agent。用户批准变更同步开发后宿主组织受限基准，不是独立盲测、完整商业产品或实物测试。

## 变更与保护

真实前版为examples/behavior/reference-console-adapt/design.json及hardware.json，原字节复制为baseline.json/baseline-hardware.json并记录SHA256。保持N16R8主控、接插件和四路下拉共6个锁定器件身份，通道1 GPIO4→6，通道3 GPIO6→4，J2.1～4位置不变；其余GPIO、UART、供电、Flash/PSRAM/分区和控制行为保持原约定。

changes及validate/plan/generate --baseline在其他门禁/EDA前比较实际前版。保护组件ID、角色和解析model_fact后的准确型号；同一事实值变更或换事实引用、删器件、删锁都不能静默绕过。锁定身份不意味着冻结本任务已约定修改的所有网络。工具不自动寻找历史，省略/替换基线不构成全局强制保护，不授予新的源码/更换器件权限。

## 实际完成

| 检查 | 结果 |
| --- | --- |
| 比较/门禁 | 12项单元与CLI检查；实际改型号/删锁/删下拉3个generate被阻断，只留比较报告，未创建工程或计划 |
| 合法变更 | 共享绑定OUTPUT_1/3、OUT_1/3网络与受影响logic_outputs功能被识别；比较报告保留待重做任务，不把任务记为执行完成 |
| 同步源码 | 旧引脚头文件检查被拒绝，随后从新共享绑定写入GPIO6/5/4/7；27份固件文件仅board_config.h和CMake应用版本0.2.0→0.2.1改变，25份相同 |
| 新EDA | CLI4.1.126.e878aa07，HALF_OFFLINE；N16R8/C2913202真实匹配，Codesign-change_hw-9b1976c527.eprj3，Schematic1/P1 |
| 网表/器件 | 13器件/10网络；独立读取前后真实导出，只变OUT_1和OUT_3，6个锁定身份保留；接口CSV和代码头文件均匹配新绑定 |
| 原理图DRC/重开 | 严格DRC通过，保存关闭重开通过；交付副本重开和工程字节未变另见relocated-check/summary.json |
| 文件格式/目视 | 0 error/1 warning/1 info；COMPANION_MISSING缺省CANVAS、REF_UNVERIFIABLE跨文档引用。实际PNG已看，OUT_1→IO6/OUT_3→IO4可见，UART文字仍密集 |
| 主机C | MinGW GCC11.4.0，C11/-Wall/-Wextra/-Werror/-O2，核心命令行为编译并运行通过；不是GPIO物理执行 |
| 目标构建 | PlatformIO6.1.18/espressif32 6.10.0/ESP-IDF5.4.0/Xtensa14.2.0+20241119，123.17秒成功；构建前后27文件哈希一致 |
| 产物/配置 | BIN866736字节、32位Xtensa ELF，静态RAM35952字节、链接Flash866332字节；实际4MiB/DIO/40MHz、PSRAM未启用，1.5MiB应用槽与历史分区未变 |
| 镜像与依赖 | esptool4.5.1识别ESP32S3/Chip ID9、应用0.2.1，校验和/验证哈希有效；8个关键链接符号在ELF中；SDK相关28文件仍与固定上游一致 |
| 旧产物拒绝 | 旧头文件、旧实际网表、旧BIN、旧接口CSV的临时副本均被拒绝，不通过改报告继承旧通过状态 |
| Python | 全量113项通过，包括12项比较/门禁、5项实际案例/旧产物检查和新增便携包跨目录用例 |
| JS | 后端JS未改，本轮未重跑历史测试 |
| 安装/交付 | 源/安装结构、包清单、仓库外比较/同步/产物核对见installation.json、installed-smoke；自有会话关闭见session-audit |
| PCB/烧录/实板 | 未执行；默认空PCB页不算产品PCB，RF/联网/PSRAM/时序/上下电没有实测结果 |

硬件子报告firmware_build=not_run保留原样，父任务的真实构建单独记录。物理N16R8仍16MiB Flash/8MiB PSRAM，本固件4MiB地址空间不等于硬件容量变更。输出只供高阻测量、无5000ms租期，状态仍是最后成功下发值而非实测。

## 证据与复核

request.md、前版/候选规格、handoff和sync_interfaces.py在examples/behavior/change-sync。源码来自不可变ESP-IDF Basic Console提交67c1de1eebe095d554d281952fde63c16ee2dca0，原28份字节未改；上游映射/补丁和许可证保留。revision-source-diff.json记录本次与前版差异。

artifacts/behavior/2026-12-06-change-sync保存实际命令/退出码/原始stdout/stderr与哈希、3个负向输入/报告、旧头文件预期拒绝、前版网表/BIN/头文件副本、新工程与构建结果。复用现有隔离SDK，无新软件安装；临时V:/W:使用前检查空闲，构建后核对归属并移除，未改SDK。

```powershell
python examples/behavior/change-sync/verify.py --evidence artifacts/behavior/2026-12-06-change-sync
```

复核是此案例的确定性核对，不是任意C/工程语义分析器。Skill0.6包含比较工具、变更文档、源代码/基线和案例工具，排除SDK/.pio缓存和完整阶段证据；包的源码基点与实际文件哈希分别记录。

当前实现以新工程重生成为主；通用增量编辑、全部固件驱动自动变更传播、产品PCB与实板未完成。与三个完整产品验收和所有输入模式的广泛行为仍有差距。
