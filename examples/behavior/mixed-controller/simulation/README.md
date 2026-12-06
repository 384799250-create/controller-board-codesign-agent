# mixed-controller 配套 Wokwi 验收

本例服务于用于嘉立创比赛的嘉立创 EDA 原生可编辑主控板工程。Wokwi只验证配套数字行为，保留原N8R8、锁定C492403排针和已构建固件，不替换元器件。完整整板制造/工厂/实板结果仍按原记录；未报名或赛事审核通过的事实不作推断。

## 直接使用

`ready/project` 含已连接 `diagram.json`、`wokwi.toml`、merged BIN、ELF、模型源码/WASM/定义/契约/测试、原固件源码和完整 `hardware/jlc-project`。在嘉立创EDA专业版4.1.126中打开该目录下的eprj3，须保留其sch/pcb/panel目录；不是只交付一个工程索引文件。

用Wokwi for VS Code打开ready/project，执行Wokwi: Start Simulator，使用合法许可；或在Wokwi网页创建未保存的ESP32-S3临时项目，载入diagram.json内容和`uart-fixture.chip.c/.chip.json`，F1选择Upload Firmware and Start Simulation并选择firmware-merged.bin。网页不读取wokwi.toml，会重新编译C模型，不宣称其服务端WASM与本地二进制字节相同。不要点击公开保存/分享；不要按默认sketch.ino编译覆盖已归档固件。网页不需要从serial monitor发送命令，单击图中按钮即可。

待`READY 0000`和`PSRAM 8388608`出现后：

1. 按SET1/SET2/SET3/SET4，灯依次亮，回应OK 1000/1100/1110/1111；QUERY应STATE 1111；CLEAR应OK 0000，四灯灭。相邻操作在5秒仿真时间内。
2. 按SET2，第2灯亮；超过5秒仿真时间不操作，应TIMEOUT 0000/灯灭；QUERY应STATE 0000。
3. 重新启动仿真、待READY后按RUN。Chips Console应8条FIXTURE PASS及FIXTURE COMPLETE: 8/8，包含非法SET 5、GPIO独立读数与GET不续租超时。运行过程中不按其他按钮。

网页实际运行约3%实时速度，5秒仿真时间可能需数分钟墙钟时间；以模拟器时钟为准，不把墙钟秒数当固件超时。本例已经真实执行8条向量和手动按键，但用户反馈仍pending。`ready/acceptance.md`是版本绑定步骤/覆盖表；请用文字说明实际操作场景、现象和接受/拒绝，宿主记录原反馈即可，不用手写JSON。

## 覆盖边界

ESP32-S3开发板模型承载CPU/UART/GPIO及8MiB Flash/8MiB Octal PSRAM行为，不是准确模组PCB模型。自定义UART器件是测试仪器，不是传感器或负载。四个LED及1k串联电阻只用于可见指示，不属于嘉立创设计BOM；UART和GPIO探针独立观测输出。真实10k下拉、EN/BOOT/去耦/电源、接插件机械、RF/热/负载行为明确未覆盖，不能用灯亮宣称电气或制造通过。

## 重建和独立测试

```text
python build-model.py --wasi-sdk <existing-wasi-sdk> --output <new-build-dir>
node test-model.cjs
python prepare.py --artifacts <archived-2026-12-06-mixed-controller> --output <new-staging-dir>
python -m codesign_agent simulation prepare <new-staging-dir>/candidate.json --output <new-session-dir>
```

prepare核对原始应用BIN固定哈希、原源码逐文件构建哈希、共享头文件、原生网表及实际SDK配置，合并0/0x8000/0x10000三段镜像，其余0xff，原ROM DIO头保持。归档构建仍来自前阶段ESP-IDF5.4.0，不冒充本轮重新编译固件。本轮新编译的是测试仪器。SDK、CLI、token不随包分发。
