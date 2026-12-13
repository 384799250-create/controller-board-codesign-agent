# Wokwi 配套运行状态 · 2026-12-13

在未保存的 S3 模板中导入早期 0x49 接线图和 LM75B 的 C、JSON，观察到芯片与连线。F1 的 Upload Firmware and Start Simulation 临时文件控件失效（Node is detached），随后浏览器工具无法确认当前网址的操作许可，停止本轮操作。没有证据表明目标 BIN 已成功加载、模型已在服务端编译或场景实际通过。没有可用的云端 CLI 运行凭据。未公开保存或提交模型。

因 SDA 与 SCL 视觉重叠调整了布线路径，交付图没有再通过网页重测。最终包仅有官方离线 lint 及本地主机/模型测试；lint 的一条信息见 wokwi-lint.json。未产生可导入的 Wokwi Agent 运行记录，用户未反馈。保留 agent=not_run、user=pending。后续合法可用的运行环境中需使用本包合并镜像并逐项保存真实现象。
