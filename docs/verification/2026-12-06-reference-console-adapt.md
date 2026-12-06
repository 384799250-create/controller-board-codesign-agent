# Basic Console参考固件适配与真实构建

日期2026-12-06。源码基点36a17f8826d923b751fd49e59daba7c492634bff；宿主为当前Codex桌面聊天，按会话身份记录GPT-6，精确模型变体未暴露，无子Agent。用户同意第四种组合验证，具体受限需求由宿主组织，非独立盲测或用户提供的真实商业固件/实板。

## 实际结果

完成adapt_firmware + generate_firmware=true + reference_console + allowed的新工作副本适配：保留真实Basic Console，新增board_set/board_status/board_clear与GPIO驱动，交付实际源码、BIN/ELF、原理图和验证。上游28份原件与上轮只读案例保持原字节，allowed不追溯授权改写它们。

本例四路GPIO4～7、UART0 GPIO43/44、13器件/10网络。状态查询是最后成功下发的逻辑状态，不是电平实测。非法参数不写GPIO；驱动失败明确返回错误，清零可部分成功且不保证同时翻转。没有前例5000ms租期。初始化在NVS/REPL前置低，外部10k下拉为复位偏置措施；未验证上下电波形。

## 来源与设计差异

上游[ESP-IDF Basic Console](https://github.com/espressif/esp-idf/tree/67c1de1eebe095d554d281952fde63c16ee2dca0/examples/system/console/basic)，v5.4，实际提交67c1de1eebe095d554d281952fde63c16ee2dca0。本轮复用先前下载原件，不再请求网络；本机framework-espidf@3.50400.0的28份相关文件逐字节匹配。

upstream-map.json映射18份原文件，其中5份修改：主应用、本地/根CMake、SDK默认配置和分区；适配补丁与新增文件列表保留。cmd_system/cmd_wifi/cmd_nvs组件、历史Kconfig和许可证原样保留。只停用light/deep sleep命令注册，以免其改写板级GPIO配置；保留help、系统常用、Wi-Fi、NVS。SDK原始NVS异常擦除和历史挂载失败格式化行为只编译，没有在设备执行。

N16R8物理16MiB Flash、8MiB Octal PSRAM。本次固件按参考4MiB地址空间、DIO/40MHz，PSRAM未启用，不能与前例16MiB/QIO/PSRAM初始化配置混用。factory从1MiB改为1.5MiB，storage移至0x190000/1MiB，结束0x290000<4MiB。扩大应用槽为余量，当前镜像也能放入原1MiB槽，未发生容量失败。没有旧设备数据迁移或原版OTA兼容结论。

## 实际验证

| 项目 | 结果/证据 |
| --- | --- |
| 父/硬件子规格 | 修正后通过；共享字段完整相等，子任务保留参考/allowed，只关闭固件交付 |
| 新EDA | CLI4.1.126.e878aa07、HALF_OFFLINE；N16R8/C2913202实时匹配，Codesign-ref_adapt_hw-4c642f799e.eprj3，Schematic1/P1 |
| 连接/器件/DRC | 13器件/10网络完整端点一致、严格原理图DRC通过、保存关闭重开通过 |
| 格式 | 0 error/1 warning/1 info；COMPANION_MISSING缺省CANVAS、REF_UNVERIFIABLE跨文档引用 |
| 目视 | 实际PNG已看，标题完整，UART标签/脚号仍较密集 |
| 主机C | MinGW GCC11.4.0、C11/-Wall/-Wextra/-Werror/-O2，编译并执行通过；四通道、非法参数、只读查询、写失败、部分清零与恢复 |
| 目标构建 | PlatformIO6.1.18、espressif32 6.10.0、ESP-IDF5.4.0、Xtensa14.2.0+20241119；130.80秒成功，无新工具安装 |
| 产物 | BIN866816字节、32位Xtensa ELF9098692字节；静态RAM35952字节，链接Flash866412字节，1.5MiB槽55.1% |
| 镜像 | esptool4.5.1：ESP32S3/Chip ID9、4MB/DIO/40MHz，校验和与验证哈希有效，应用0.2.0、ESP-IDF5.4.0 |
| 分区/SDK/接口 | 读取实际sdkconfig、分区BIN（含校验）、实际EDA网表/头文件及构建产物哈希，通过；8个关键符号在ELF中 |
| Python | 案例6项正反检查、完整95项通过；包测试覆盖适配配置/许可证/本地组件/独立选项 |
| JS | 后端JS未改，本轮未重跑历史测试 |
| 安装/交付副本 | 结构与仓库外调用见installation.json/installed-smoke；交付副本实际重开和字节不变见relocated-check/summary.json；仅本阶段会话核查见session-audit |
| PCB/上传/实板 | 未执行；PSRAM、RF/网络、真实UART/调度、复位掉电等均无实板结果 |

硬件子报告firmware_build=not_run保持原样；父任务实际构建另记，不以原理图通过替代编译或以编译替代运行。默认空PCB页不是产品PCB。

## 失败与复现

初版规格复用时重复追加framework事实，校验器拒绝；原始错误输入保存在rejected-inputs，失败validate目录和命令01/02不覆盖。修正唯一ID后用新目录重新校验。首轮权限测试缺少临时acceptance.json导致测试夹具错误，修正后6项通过，原始失败日志保留，没有改低门禁。

构建复用work/firmware-tooling隔离环境，并临时将V:映射工具缓存、W:映射本例目录，使用W:/firmware子路径避免已知Windows长路径和盘符根路径问题。映射创建前检查空闲，构建后核对归属并移除；SDK源文件未修改。构建环境与实际包版本见build-environment.json，源码快照哈希见build-source-hashes.json。

复核入口examples/behavior/reference-console-adapt/verify.py，证据artifacts/behavior/2026-12-06-reference-console-adapt。它是本例固定条件复核器，不自动分析任意C/Kconfig；需要完整仓库/交付证据。raw flasher_args.json保留构建树文件名，flash-files.json另映射交付文件和实际偏移；本轮没有执行烧录命令。

包0.5携带源码、本地组件、Kconfig.projbuild、LICENSE和适配补丁，排除SDK、工具链、.pio缓存及完整历史证据。清单逐字节识别包内容，源码基点不冒充未提交内容身份。当前四种组合各有受限记录，仍未完成三个完整产品验收、所有输入入口的广泛行为或其他主控平台验证。
