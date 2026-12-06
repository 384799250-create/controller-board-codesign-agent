# 制造审核与生产定版工具实际验证

本轮开发production prepare/check/freeze，接续已有BOM在线匹配和载框工程提案。工具已实现审核文件快照、精确BOM/坐标/文件差异、版本绑定审核记录和定版封存；真实工厂回复与最终生产稿未收到，当前有限案例仍不可投产。本轮没有重新画PCB/构建固件、上传或联系工厂、下单/付款、实板操作，也未更新本机安装Skill0.7。

## 当前案例的实际执行

以b39da4259705b90af62fd803c903a017b9a0d9f7为代码基线，读取原载框审阅CAM、6种料/13件准确BOM、10SMD/3THT坐标、载框SVG和名义计划，建立manufacturing candidate 0.1。project_id为mixed_controller，stage=engineering_review，scope为assembly=true/panel=true/programming=false；坐标声明mm/顶视/+14.6,+39.94平移，保留初始锁定J2/C492403。

prepare实际复制15份候选文件，逐一验证原哈希，BOM/CPL逐位号一致为13/13。原D01～D04以具体问题加入审核，不填写任何虚构工厂结论。九项必需审核记录中，本地名义CAM检查可引用既有geometry-check.json的准确原字节；复制原始结果至evidence，仅将local_verification记录为accepted，并说明载框EDA DRC和工厂批准未执行。初次review.json保留，后续记录为review-current.json。

check与freeze均实际执行并按预期返回1：8项工厂/最终生产稿及D01～D04审核记录仍open，另有engineering_review阶段未转最终生产候选，共9个阻塞。freeze-attempt中只有报告，没有production-snapshot.zip。退出1在命令日志明确记为expected_exit_code=1/expected_result_observed=true，不被改写成通过，也不是代码执行故障。

收口脚本的08次调用误用了runpy入口，09次统计把15份文件误计为14，均保留失败日志；10次修正调用/统计后完成原件、安装和旧包哈希核查。核心prepare/check/freeze的实际记录未改。

当前候选指纹、准确15文件哈希和阻塞详情见artifacts/behavior/2026-12-06-production-review/check-current/production-report.json。用户不必维护JSON；宿主应先读工厂真实回复/生产稿，再生成新候选和有依据的审阅记录。

## 软件验证范围

单元测试覆盖：

- 文件/证据字节变化、旧版本指纹的acceptance、缺失/拒绝/弱化审核项、缺审阅者或时区时间、路径越界、输出覆盖与大小写文件ID冲突。
- 基线锁定与D01等问题保留、范围不能静默缩小，改版清空旧acceptance；BOM替代、器件旋转和重复位号/THT遗漏/单位错误。
- 仅原点改变后位号归一保持；重复平移报告未解释整体偏移，并增加design_change_review。
- 裸PCB不强制固件/BOM/贴片；明确工厂烧录才要求镜像与相关审核。工程审阅阶段即使填齐记录也不能冻结为最终候选。
- fixture证据不能用于actual；合成样例填齐只生成NOT FOR PRODUCTION的test-fixture-snapshot.zip，release_eligible_from_records=false。
- 测试也在临时目录用合成来源声明覆盖actual快照分支，验证其仍不声称工厂身份已认证；这些是软件分支覆盖，相关假回复/ZIP不会作为真实批准交付。
- ZIP逐文件字节/清单验证、审阅记录/基线/证据一起迁移后可重验；打包Skill在仓库外从宿主桥接入口prepare/freeze/check，路径不依赖开发仓库。

完整181项Python回归通过，其中制造审核24项、便携包新增1项；Skill结构校验通过。退出码见commands中的完整回归和便携包检查。新增依赖均为Python标准库，既有CAM几何检查仍按任务使用已有shapely。工具仅核对记录是否完整及其文件/版本一致性，不认证供应商、不判断原文工程内容是否充分、不执行任何外部审批或资金动作。

## 交付与后续

源Skill/工具与便携包升级到0.8，工作流补充步骤8/9。新包提供production入口、文档和明确标记的假制造数据；真实案例审核快照单独提供。已安装0.7及原PCB/固件、载框/BOM交付ZIP保持原字节，命令日志与源文件摘要随阶段保留。

下一步仍是拿到嘉立创真实工程回复和最终生产稿，针对D01成品孔、D02钢网/热孔/回流、D03夹持/刀径/分板/天线、D04准确物料/方向逐项落实；之后以当前review-current.json作基线，准备真实production_candidate、运行实际复验并记录证据。工程工具已补上接收/核对/封存能力，不把“开发完成”写成该板“可投产”。
