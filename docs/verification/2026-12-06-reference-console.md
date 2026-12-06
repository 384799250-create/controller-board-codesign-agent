# 只读参考源码、仅硬件交付验证

日期：2026-12-06。源码基点209518fc46a939a93013757c446b33334baddd92；宿主为当前Codex桌面聊天，模型族按会话身份记录GPT-6，精确变体未暴露；没有子Agent。原始需求为用户同意验证方向后宿主组织的受限案例，非独立盲测、非已有实物。

## 结果与范围

已完成真实上游源码只读分析与对应受限硬件实际生成。选择ESP32-S3及上游默认UART、无自定义覆盖、匹配ROM/bootloader UART0映射时，TX=GPIO43/模组脚37/J3.3、RX=GPIO44/脚36/J3.4，115200、8N1、无流控，与实际网表一致。没有运行设备的实际sdkconfig或现成BIN，不能认定已有部署固件/运行兼容。

hardware_only、firmware=null、generate_firmware=false、reference_source=reference_console、reference_modification=forbidden贯穿共享契约与规划。此轮未生成/修改/编译/烧录/执行参考固件；下载的原样.c/.h是参考文件，不是生成的固件。GPIO4～7及四路10k下拉只作扩展预留，不提供前例四路控制/超时功能。当前原型无USB连接器、自动下载或保护电路，需外接3.3V逻辑USB-UART与稳压供电。

## 参考身份与分析

上游[ESP-IDF Basic Console](https://github.com/espressif/esp-idf/tree/67c1de1eebe095d554d281952fde63c16ee2dca0/examples/system/console/basic)，标签v5.4，实际提交67c1de1eebe095d554d281952fde63c16ee2dca0。选定28份应用、配置、命令组件、控制台/UART/启动/SoC依赖及许可证原字节，非完整SDK。文件SHA256、Git blob SHA1和永久来源见source-manifest.json；reference-before.json保存基线，原件设只读。获取时TLS EOF、断连和错误假设头文件路径404均保留，最终curl完成，不掩盖失败。

宿主分析与14处源码行链接见examples/behavior/reference-console/reference-analysis.json。默认宏中TX/RX=-1表示驱动保持已有路由，继承的43/44需沿SoC/启动路径追溯；流控字段C零初始化对应DISABLE=0。参考defaults是4MiB Flash，N16R8物理16MiB不改变该配置，不能挪用前例16MiB/CONSOLE_NONE配置。NVS、phy、factory、storage静态范围终点0x210000小于4MiB；没有生成分区二进制，应用是否适合1MiB槽尚未编译。NVS异常擦除重建、历史文件系统失败格式化仅记录，未执行。Wi-Fi/睡眠唤醒、USB分支和自定义UART需另行检查。

## 实际工具结果

嘉立创EDA专业版4.1.126.e878aa07，HALF_OFFLINE。此前已安装Skill包0.3桥接执行validate/plan/generate，未改生成器后端。

| 检查 | 实际结果 |
| --- | --- |
| 规格/规划 | 通过，参考来源、禁止修改和无固件产物选项保留 |
| 首次生成 | 库getProLibSource超时30s；generated失败报告、部分工程failed-created-project及会话清理状态保留 |
| 重试生成 | generated-retry为最终工程；Codesign-ref_console-78a8f25e96.eprj3，Schematic1/P1 |
| 精确器件 | ESP32-S3-WROOM-1-N16R8 / C2913202，实时库身份核对通过 |
| 连接/器件 | 13器件、10网络完整端点一致，BOM/导出网表另行核对 |
| 严格原理图DRC | 通过 |
| 格式 | 0 error / 1 warning / 1 info；COMPANION_MISSING缺省CANVAS，REF_UNVERIFIABLE跨文档引用 |
| 保存关闭重开 | 通过，真实响应保留 |
| 原件字节/离线案例 | 28份哈希一致，选定UART静态条件匹配；未发现BIN/ELF |
| 案例正反检查 | 6项通过，含USB、改脚、篡改副本、权限改变、错用前例Flash配置的拒绝 |
| Python回归 | 全量88项通过，含便携包中参考不强制固件输出的新增检查 |
| JS测试 | 本轮未重新运行；后端JS未改，不把历史13项当本轮结果 |
| 固件构建/PCB/实板 | 均未执行 |

实际PNG已查看，标题可读，UART标签/脚号仍较密集。交付副本独立重开、13器件/10网络、DRC、工程字节与会话关闭记录在relocated-check/summary.json；安装包0.4与源/安装结构、仓库外调用记录在installation.json和commands目录。结论不得扩张为完整产品、实际Flash/RF/PSRAM/时序/上下电验证。

## 复核与证据

输入见examples/behavior/reference-console，完整证据见artifacts/behavior/2026-12-06-reference-console。verify.py是此固定案例的复核器，不是自动理解任意C/Kconfig的分析工具。失败与成功目录分别保留，acceptance.json显式选择generated-retry。

```powershell
python examples/behavior/reference-console/verify.py --evidence artifacts/behavior/2026-12-06-reference-console
```

命令原始stdout/stderr、退出码和哈希见commands/01至07；交付与安装收尾追加新编号，不覆盖已有记录。便携Skill含案例输入和复核脚本，不含28文件快照或完整EDA工程；复核依赖本仓库证据或完整案例交付。最终阶段文件摘要见phase-summary.json与phase-hashes.json，避免把摘要自引用当源码身份。
