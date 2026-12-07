# 本轮保留的开发过程

- 初期`work/pcb-test-01`、`pcb-target-02/03`和各session保留，不把旧阶段0.9观察绑定给目标板。最终补板框/铺铜定义和脚别名来源后重新生成候选。
- 归档脚本首次按`uart-fixture.wasm`读取失败（FileNotFoundError/exit1），检查实际wokwi.toml后修正为`uart-fixture.chip.wasm`；未重编译/上传或伪造首次成功。
- 一次包含无效architecture上下文的文档patch原子失败，按实际文件重做；不是功能测试失败。
- 证据初稿统一字段名可能暗示本地ELF/WASM也上传。修正为source_snapshot_sha256并逐项列browser_use；本地ELF/WASM仅字节比对，网页实际上传diagram、merged BIN、模型C/JSON。旧草稿快照移至work/pcb-target-observed-draft-01，重新通过observe生成ready，指纹没有改变。
- 226项Python/13项JS全回归通过，含25项目标PCB测试；日志按真实输出保留。最后变更为文档和证据措辞，未改运行输入，随后只复核相关快照/包/CAM，不无故反复全回归。
- 用户验收pending、完整整板物理仿真缺口和原工厂/实板待办保留。没有隐式安装Skill0.10。
