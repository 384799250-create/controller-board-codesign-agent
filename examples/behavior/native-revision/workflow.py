"""Replay the actual N8R8 board change through the optional workflow; no approvals."""
import argparse
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parent
ROOT = CASE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'examples/workflow-project'))
from codesign_agent.production import check, need, read_json, sha
from codesign_agent.workflow import Store, import_simulation
from prepare_mixed import make as start


def make(arc, output):
    ready = CASE / 'ready'
    release = arc / 'manufacturing/review'
    production = check(read_json(release/'review.json'), release)
    need(production == read_json(release/'production-report.json') and production['status'] == 'blocked',
         'Expected current unapproved manufacturing proposal')
    start(output)
    store = Store(output)
    change = store.change(dict(base_revision=1, stage='requirements', areas=['requirements','pins'],
        configuration=None, note='宿主改版验证：J2 顺序和器件锁定不变，交换 OUT_1 / OUT_3 的 GPIO，保留原理图批注。'))
    need({'pcb','agent_test','user_test','manufacturing'} <= set(change['event']['affected']),
         'Change did not invalidate the original board acceptance')

    def record(stage, note, items, status='completed', blockers=None):
        rows = [dict(path=str(path.resolve()), sha256=sha(path), description=title, kind=kind)
                for path, title, kind in items]
        return store.record(dict(base_revision=store.load()['revision'], stage=stage, status=status,
            note=note, blockers=blockers or [], evidence=rows), CASE)

    spec = (CASE/'design.json','新版共享规格与固件选项','design_record')
    record('requirements','外部针序固定，内部通道对应 GPIO6、5、4、7；UART 与超时策略不变。',
           [spec, (arc/'change-report.json','改版影响和端子锁定检查','tool_execution')])
    record('solution','保留 N8R8 模组底板与 C492403 排针。原生增量改版，未更换器件。',[spec])
    record('circuit','嘉立创原生原理图修改了 U1 两条短线与 J2 注释；重开后批注仍在。',[
        (arc/'revision-report.json','改版、重开与原件保护记录','tool_execution'),
        (arc/'exports/schematic.png','新原理图','design_record'),
        (arc/'exports/bom-utf8.tsv','原生 BOM 的 UTF-8 副本','design_record')])
    record('firmware','ESP-IDF 0.3.1 已构建；ELF 和 BIN 的通道引脚与实际网表相符。',[
        (ready/'project/firmware-merged.bin','新版目标固件','firmware_image'),
        (ready/'project/target-build.txt','构建日志','tool_execution'),
        (ready/'project/merge-map.json','镜像、偏移和编译引脚表','tool_execution')])
    record('pcb','嘉立创 PCB2 已局部改线，188 条原生铜线段，J2 位置锁定。DRC 与独立铜连接通过。',[
        (ready/'project/board-test/target-pcb.png','目标板铜层与接插件','tool_execution'),
        (ready/'project/board-test/pcb-test-report.json','实际 PCB 与 CAM','tool_execution'),
        (arc/'manufacturing/cam-delta.json','改版前后制造几何差异','tool_execution')])
    import_simulation(store, ready/'session.json', 'agent', store.load()['revision'])
    record('user_test','等待用户按新版四个场景操作。网页重复启动须重载合并 BIN。',[
        (ready/'acceptance.md','新版场景与覆盖','design_record')],'awaiting_user',
        ['缺少本版真实用户反馈。','C1～C3 瞬态待专项验证。'])
    record('manufacturing','新版载框仅为本地工程审核提案。BOM 和坐标语义不变，未继承旧批准。',[
        (release/'production-report.json','新版审核状态及 15 份文件身份','tool_execution')],'blocked',
        ['待本版工程复核、嘉立创审核、D01～D04 处理和最终生产稿。'])
    record('physical','尚无新版实物。',[],'pending',['实板未运行。'])
    return record('delivery','已备原生工程、固件和配套仿真，仍未生产定稿。',[],'blocked',
                  ['等待用户、工程审核及实板验证。'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    state = make(args.artifacts, args.output)
    print(state['revision'], [(s['id'], s['status']) for s in state['stages']])
