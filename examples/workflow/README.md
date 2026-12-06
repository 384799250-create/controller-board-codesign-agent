# v0.2 工作流规格示例

以下全部为合成规格，仅用于表达和校验测试。器件、源码参考和框架均非实际设计依据，没有自然语言宿主执行、EDA 或固件构建证据。

| 文件 | 入口 | 模式 | 固件交付 | 参考资料与修改约定 |
| --- | --- | --- | --- | --- |
| hardware_only.json | 已有硬件 | hardware_only | 否 | 无参考 |
| hardware_reference.json | 混合输入 | hardware_only | 否 | 有参考，禁止修改 |
| codesign.json | 只有产品目标 | codesign | 是 | 无参考 |
| adapt_reference.json | 已有硬件 | adapt_firmware | 是 | 有参考，允许在约定内修改 |

四份文件均可用 `python -m codesign_agent validate <文件> --output <新目录>` 校验。适配模式也允许只交付硬件；测试另覆盖这种组合及 unspecified 权限。无参考时修改约定为 null，未约定的现有参考为 unspecified，不可默认允许修改。

新规格将共享绑定放在 interface_bindings，不论是否交付固件都检查端点并导出 interface_symbols。详见 [规格文档](../../docs/specification.md)。旧 v0.1 示例保持原样；不要只改 purpose 就拿合成数据做真实设计。
