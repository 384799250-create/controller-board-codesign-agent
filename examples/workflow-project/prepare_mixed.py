"""Prepare a real-record workflow; no new EDA, build or approval is run."""
import argparse
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from codesign_agent.production import read_json, sha, write_json
from codesign_agent.simulation import check
from codesign_agent.workflow import STAGES, prepare


def make(output):
    with tempfile.TemporaryDirectory(prefix='mixed-workflow-') as tmp:
        return _make(output, Path(tmp)/'simulation-report.json')


def _make(output, report):
    case=ROOT/'examples/behavior/mixed-controller'
    ready=case/'pcb-test/ready'
    simulation = check(read_json(ready/'session.json'), ready)
    if simulation['agent'] != 'passed' or simulation['user'] != 'pending':
        raise ValueError('This example requires its original Agent-only observation')
    write_json(report, simulation)
    def proof(path,kind,description):
        return dict(path=str(path.resolve()),sha256=sha(path),kind=kind,description=description)
    records={
        'inventory':('completed','混合输入基准：锁定C492403四针排针，四路输出顺序固定；不是用户实物库存。',[],[
            proof(case/'inventory.json','design_record','已有与待推荐硬件记录')]),
        'requirements':('completed','四路UART控制、GET不续租、5000ms失联清零。需求来自已归档工程基准，后续仍可修改。',[],[
            proof(case/'request.md','design_record','原始设计任务'),proof(case/'design.json','design_record','共享设计规格与固件独立选项')]),
        'solution':('completed','本例选择N8R8模组+定制底板，保留J2锁定身份；开发板和裸芯片路径可用于其他产品。',[],[
            proof(case/'design.json','design_record','当前方案与约束')]),
        'circuit':('completed','原生嘉立创EDA工程已交付。13器件/10网络，按历史真实DRC、重开及本轮PCB文件复核记录范围引用。',[],[
            proof(ready/'project/hardware/jlc-project/Codesign-mixed_hw-c574713f34.eprj3','design_record','嘉立创原生工程索引（完整工程在0.10测试包中）'),
            proof(ready/'project/board-test/pcb-test-report.md','tool_execution','目标PCB网络与电路检查报告')]),
        'firmware':('completed','N8R8对应固件已真实构建，8MiB Flash/8MiB PSRAM；本流程初始化未重新编译。',[],[
            proof(ready/'project/04-target-build.stdout.txt','tool_execution','DUT固件真实构建日志'),
            proof(ready/'project/firmware-merged.bin','firmware_image','当前被测固件镜像'),
            proof(ready/'project/model-build.json','tool_execution','自定义数字测试仪器真实构建记录'),
            proof(ready/'project/merge-map.json','tool_execution','固件合并来源与偏移'),
            proof(ready/'project/build-source-hashes.json','tool_execution','固件源码字节记录')]),
        'agent_test':('completed','PCB派生Wokwi数字测试台8/8、手动四路及失联清零通过。完整整板物理仿真未完成。',[],[
            proof(report,'tool_execution','本次核对仿真与原生 PCB、CAM、规格及固件指纹'),
            proof(ready/'evidence/0-0.txt','agent_execution','本轮网页控制台转录'),
            proof(ready/'project/board-test/pcb-test-report.json','tool_execution','实际原生PCB与CAM连接检查')]),
        'user_test':('awaiting_user','Agent自测已执行，用户尚未反馈；等待用户操作并描述实际现象。',[
            '用户反馈pending，不由Agent代签。','C1～C3瞬态、电源/EN/BOOT/负载/RF/热没有完整物理模型。'],[
            proof(report,'tool_execution','数字仿真状态：Agent passed / 用户 pending')]),
        'pcb':('completed','50.8×45.72mm两层板，79焊盘/189线段/58via；独立CAM10网/50接触点/70孔通过。设计/连接检查完成，未获生产定稿批准。',[],[
            proof(ready/'project/board-test/target-pcb.png','tool_execution','真实铜层与焊盘位置（静态核对图）'),
            proof(ready/'project/board-test/pcb-test-report.json','tool_execution','原生PCB与制造铜连接报告')]),
        'manufacturing':('blocked','嘉立创BOM曾实际匹配6种准确料号/13件。仍缺工厂回复与最终生产稿批准。',[
            'D01 成品孔/针脚公差','D02 热孔/钢网回流','D03 载框/夹具/分板与天线','D04 物料方向及最终坐标'],[
            proof(ROOT/'docs/verification/2026-12-06-production-review.md','design_record','制造审核门禁与未放行报告')]),
        'physical':('pending','尚无本例制造焊接实物，没有实板烧录、供电/负载/RF/热结果。',[
            '等待实物及对应测试授权/条件。'],[proof(case/'physical-test.md','design_record','实板测试计划（尚未执行）')]),
        'delivery':('blocked','工程、固件与数字测试资料可审阅；可生产交付尚未完成。',[
            '用户验收pending；工厂D01～D04 open；实板not_run。'],[]),
    }
    manifest={'workflow_version':'0.2','project':{'id':'mixed_ctrl','title':'四路控制主板 · 协同开发流程'},
        'delivery':{'form':'module','custom_pcb':True,'rationale':'本例需要小型可集成控制板；采用准确N8R8模组，底板按接口与制造要求定制。',
                    'purchased':[{'id':'output_header','model':'PZ254V-11-04P / C492403','locked':True,'source':'mixed-controller/inventory.json','note':'用户基准锁定四针排针和通道顺序。'},
                                 {'id':'controller','model':'ESP32-S3-WROOM-1-N8R8 / C2913201','locked':False,'source':'mixed-controller/design.json','note':'本例推荐的模组；不是开发板。'}]},
        'firmware':{'generate':True,'reference':True,'modification':'allowed','runnable':True},
        'stages':[dict(id=key,status=records[key][0],note=records[key][1],blockers=records[key][2],evidence=records[key][3]) for key,_,_ in STAGES]}
    return prepare(manifest,ROOT,output)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path)
    print(make(p.parse_args().output))
