"""Entry points for module selection, spec checks, and real schematic generation."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import subprocess
from zipfile import BadZipFile

from .spec import design_contract, interface_bindings, validate


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def read_spec(path):
    raw = path.read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Specification exceeds the 2 MB input limit")

    def nonfinite(value):
        raise ValueError("Non-finite JSON number: " + value)

    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object,
                      parse_constant=nonfinite), hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_outputs(output, data, report):
    # Never overwrite a previous report or partially replace design artifacts.
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "report.json", report)
    lines = ["# 设计规格检查", "", "状态：`" + report["status"] + "`", "",
             "仅检查声明的一致性；尚未生成 EDA 工程或固件，也未执行硬件验证。", ""]
    for finding in report["findings"]:
        lines.extend([f"- [{finding['severity']}] {finding['code']} `{finding['path']}`",
                      "  " + finding["message"].replace("\n", " "),
                      "  处理：" + finding["action"].replace("\n", " ")])
    if not report["findings"]:
        lines.append("声明范围内的规格检查通过。器件支持与工程生成仍需后续适配器验证。")
    lines.extend(["", "## 检查范围与限制", ""] + ["- " + text for text in report["limits"]])
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if report["status"] != "spec_checks_passed":
        return
    write_json(output / "design-contract.json", design_contract(data))
    pins = {pin["id"]: pin for pin in data["pins"]}
    bindings = interface_bindings(data)

    def cell(value):
        value = str(value)
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r")) else value

    with (output / "interfaces.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        symbol_column = "interface_symbols" if data["spec_version"] == "0.2" else "firmware_symbols"
        writer.writerow(["net", "net_kind", "component", "pin_id", "pin_name", "direction", symbol_column])
        for net in data["nets"]:
            for pin_id in net["pins"]:
                pin = pins[pin_id]
                symbols = [binding["symbol"] for binding in bindings
                           if binding["net"] == net["id"] and binding["controller_pin"] == pin_id]
                writer.writerow(map(cell, [net["id"], net["kind"], pin["component"], pin_id, pin["name"],
                                           pin["direction"], ";".join(symbols)]))


def main(argv=None):
    parser = argparse.ArgumentParser(description="ESP32 模组选型、规格检查、受限原理图规划与 EDA 生成（供宿主 Agent 或直接调用的确定性工具）")
    commands = parser.add_subparsers(dest="command", required=True)
    checker = commands.add_parser("validate", help="检查结构、来源引用、连接与声明预算")
    checker.add_argument("spec", type=Path)
    checker.add_argument("--output", type=Path, help="输出到一个尚不存在的目录")
    planner = commands.add_parser("plan", help="检查真实器件支持范围并输出受限原理图规划（不启动 EDA）")
    planner.add_argument("spec", type=Path)
    planner.add_argument("--output", type=Path, required=True)
    planner.add_argument("--selection", type=Path, help="先执行选型并核对规格中的型号与需求")
    planner.add_argument("--choose-model", help="从选型需求允许的候选中明确选择型号；需同时提供 --selection")
    generator = commands.add_parser("generate", help="通过本机 EDA CLI 创建、回读并验证原理图")
    generator.add_argument("spec", type=Path)
    generator.add_argument("--cli", type=Path, required=True)
    generator.add_argument("--output", type=Path, required=True)
    generator.add_argument("--selection", type=Path, help="先执行选型门禁；阻止不支持或不一致的生成")
    generator.add_argument("--choose-model", help="明确选择型号；需同时提供 --selection")
    generator.add_argument("--cache-dir", type=Path, help="保存已验证器件身份的缓存目录；使用时仍实时核对")
    selector = commands.add_parser("select", help="按官方资料比较受支持的 ESP32 模组，不启动 EDA")
    selector.add_argument("spec", type=Path, help="选型需求 JSON")
    selector.add_argument("--output", type=Path, required=True)
    selector.add_argument("--design-spec", type=Path, help="检查能否交给已有原理图规格模板；不自动改写锁定型号")
    selector.add_argument("--choose-model", help="明确选择满足需求的准确型号；推荐理由及主推荐仍保留")
    reviser = commands.add_parser("changes", help="比较v0.2基线与候选，保护基线锁定并列出受影响接口/复验任务")
    reviser.add_argument("spec", type=Path, help="候选新规格")
    reviser.add_argument("--baseline", type=Path, required=True, help="实际前一版本规格，不能用候选替代")
    reviser.add_argument("--output", type=Path, required=True)
    for action, title in (("board","在已验证的嘉立创原理图新副本生成 LM75B 扩展板"),
                          ("firmware","根据实际扩展板准备 ESP-IDF 固件源码"),
                          ("build","从已验证扩展板编译、合并并核对 ESP-IDF 固件，不烧录"),
                          ("simulation","以实际扩展板和固件构建准备 Wokwi 配套验收")):
        command = commands.add_parser("expansion-"+action, help=title)
        command.add_argument("spec", type=Path)
        command.add_argument("--output", type=Path, required=True)
        if action=="board":
            command.add_argument("--generated", type=Path, required=True)
            command.add_argument("--cli", type=Path, required=True)
        else:
            command.add_argument("--hardware", type=Path, required=True)
        if action=="build":
            command.add_argument("--pio-python", type=Path, required=True)
            command.add_argument("--pio-core", type=Path, required=True)
        if action=="simulation":
            command.add_argument("--source", type=Path, required=True)
            command.add_argument("--build", type=Path, required=True)
    editor = commands.add_parser("revise", help="在嘉立创原生工程新副本中改 N8R8 内部引脚或 LM75B 扩展板 A0")
    editor.add_argument("spec", type=Path)
    editor.add_argument("--baseline", type=Path, required=True)
    editor.add_argument("--project", type=Path, required=True, help="实际前版 .eprj3 文件")
    editor.add_argument("--cli", type=Path, required=True)
    editor.add_argument("--output", type=Path, required=True)
    editor.add_argument("--pcb", action="store_true", help="同时执行已核实布局的 PCB ECO、局部布线及 CAM 检查")
    producer = commands.add_parser("production", help="准备制造审核快照、核对BOM/CPL与审核记录、封存定版文件（不下单）")
    production_actions = producer.add_subparsers(dest="production_action", required=True)
    for action in ("prepare", "check", "freeze"):
        command = production_actions.add_parser(action)
        command.add_argument("spec", type=Path, help="prepare用候选清单；check/freeze用review.json，均由宿主根据实际资料生成")
        command.add_argument("--output", type=Path, required=True, help="尚不存在的输出目录")
        if action == "prepare":
            command.add_argument("--baseline", type=Path, help="实际前版review.json；保留锁定与问题，不继承旧批准")
    simulator = commands.add_parser("simulation", help="准备 Wokwi 配套验收包、检查版本绑定或导入实际运行/用户反馈")
    simulation_actions = simulator.add_subparsers(dest="simulation_action", required=True)
    for action in ("prepare", "check", "observe"):
        command = simulation_actions.add_parser(action)
        command.add_argument("spec", type=Path)
        command.add_argument("--output", type=Path, required=True)
        if action == "observe":
            command.add_argument("--observation", type=Path, required=True, help="宿主根据真实运行/用户原反馈整理的版本绑定记录")
    local = commands.add_parser("circuit", help="从嘉立创目标板核对局部 RC 电路、求解与离线复核")
    local_tasks = local.add_subparsers(dest="circuit_action", required=True)
    for action in ("run", "verify"):
        task = local_tasks.add_parser(action, help="ngspice 本地计算" if action=="run" else "离线重算波形指标")
        task.add_argument("manifest", type=Path)
        task.add_argument("--design", type=Path, required=True)
        if action=="run":
            task.add_argument("--ngspice", type=Path, required=True)
            task.add_argument("--output", type=Path, required=True)
        else:
            task.add_argument("--study", type=Path, required=True)

    from . import scope_cli, assembly_cli
    assembly_cli.options(commands)
    scope_cli.options(commands)
    bench = commands.add_parser("bench", help="从实际嘉立创 PCB、飞针导出、IPC 及适用固件准备实板验收单")
    plans = bench.add_subparsers(dest="bench_action", required=True)
    plan = plans.add_parser("prepare", help="核验后创建新测点资料包")
    plan.add_argument("manifest", type=Path)
    for name in ("design","ipc","output","image","elf"):
        plan.add_argument("--"+name, type=Path, required=name not in ("image","elf"))
    plans.add_parser("verify", help="从包内原始文件重算并比较测点图和验收单").add_argument("folder", type=Path)
    pcb_tester = commands.add_parser("pcb-test", help="从嘉立创原生PCB、焊盘回读与CAM实际检查目标板（受限适配器）")
    pcb_tester.add_argument("spec", type=Path)
    pcb_tester.add_argument("--output", type=Path, required=True)
    for command in (checker, planner, generator):
        command.add_argument("--baseline", type=Path, help="先比较实际基线并阻断锁定冲突，再执行本命令")
    flow = commands.add_parser('workflow', help='硬件组合、工程阶段/产物/版本及可选本地网页流程图')
    actions = flow.add_subparsers(dest='workflow_action', required=True)
    for action in ('prepare', 'check', 'record', 'serve', 'inbox', 'reply', 'import-simulation', 'import-circuit', 'run-circuit', 'check-circuit', 'import-bench', 'check-bench', 'import-scope', 'check-scope', 'import-assembly', 'check-assembly'):
        command = actions.add_parser(action)
        command.add_argument('spec', type=Path, help='prepare用宿主清单，其余用工作流目录')
        if action == 'prepare': command.add_argument('--output', type=Path, required=True)
        if action == 'record': command.add_argument('--observation', type=Path, required=True)
        if action == 'inbox': command.add_argument('--revision',type=int)
        if action == 'reply':
            command.add_argument('--revision',type=int,required=True)
            command.add_argument('--topic',required=True)
            command.add_argument('--after',type=int,required=True)
            command.add_argument('--reply-to',type=int,required=True)
            command.add_argument('--text',required=True)
        if action == 'serve': command.add_argument('--port', type=int, default=8765)
        if action in ('import-circuit','run-circuit'):
            command.add_argument('--manifest',type=Path,required=True)
            command.add_argument('--design',type=Path,required=True)
            if action == 'import-circuit':
                command.add_argument('--study',type=Path,required=True)
            else:
                command.add_argument('--ngspice',type=Path,required=True)
                command.add_argument('--output',type=Path,required=True)
            command.add_argument('--base-revision',type=int,required=True)
        if action == 'import-bench':
            command.add_argument('--plan',type=Path,required=True)
            command.add_argument('--base-revision',type=int,required=True)
        if action == 'import-scope':
            command.add_argument('--capture',type=Path,required=True,action="append")
            command.add_argument('--base-revision',type=int,required=True)
        if action == 'import-assembly':
            command.add_argument('--inspection',type=Path,required=True)
            command.add_argument('--base-revision',type=int,required=True)
        if action in ('check-circuit','check-bench','check-scope','check-assembly'):
            command.add_argument('--revision',type=int)
        if action == 'import-simulation':
            command.add_argument('--session', type=Path, required=True)
            command.add_argument('--actor', choices=['agent', 'user'], required=True)
            command.add_argument('--base-revision', type=int, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "assembly" or (args.command == "workflow" and args.workflow_action in ("import-assembly","check-assembly")):
            print(json.dumps(assembly_cli.execute(args),ensure_ascii=False,indent=2))
            return 0
        if args.command == "scope" or (args.command == "workflow" and args.workflow_action in ("import-scope","check-scope")):
            print(json.dumps(scope_cli.execute(args),ensure_ascii=False,indent=2))
            return 0
        if args.command == "bench" or (args.command == "workflow" and args.workflow_action in ("import-bench","check-bench")):
            from . import bench_archive, workflow_bench
            from .workflow import Store
            try:
                if args.command == "bench":
                    verified = args.bench_action == "verify"
                    report = bench_archive.verify(args.folder) if verified else bench_archive.prepare(
                        args.manifest,args.design,args.ipc,args.image,args.elf,args.output)
                    result = bench_archive.receipt(report,verified=verified)
                elif args.workflow_action == "import-bench":
                    state = workflow_bench.import_plan(Store(args.spec),args.plan,args.base_revision)
                    result = dict(status="plan_saved",revision=state["revision"],event=state["event"],
                                  stages={s["id"]:s["status"] for s in state["stages"]})
                else:
                    result = workflow_bench.check_stored(Store(args.spec),args.revision)
            except (KeyError,TypeError,IndexError,StopIteration,ImportError,BadZipFile,EOFError,
                    AttributeError,ArithmeticError) as error:
                raise ValueError(f"测点资料复核失败：{error}") from error
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0
        if args.command == 'workflow':
            from .workflow import Store, prepare
            if args.workflow_action == 'serve':
                from .workflow_web import serve
                serve(args.spec, args.port)
                return 0
            if args.workflow_action == 'prepare':
                data, _ = read_spec(args.spec)
                result = prepare(data, args.spec.resolve().parent, args.output)
            elif args.workflow_action in ('import-circuit','run-circuit','check-circuit'):
                from .workflow_circuit import check_stored,import_circuit,run_circuit
                try:
                    store = Store(args.spec)
                    if args.workflow_action=='check-circuit':
                        result = check_stored(store,args.revision)
                    else:
                        if args.workflow_action=='run-circuit':
                            state = run_circuit(store,args.manifest,args.design,args.ngspice,
                                                args.output,args.base_revision)
                        else:
                            state = import_circuit(store,args.manifest,args.design,args.study,args.base_revision)
                        stage = next(r for r in state['stages'] if r['id']=='electrical')
                        result = dict(status='circuit_record_saved',revision=state['revision'],
                                      electrical=stage['status'],blockers=stage['blockers'],event=state['event'])
                except (KeyError,TypeError,IndexError,StopIteration,ImportError,BadZipFile,EOFError,
                        AttributeError,ArithmeticError) as error:
                    raise ValueError(f"电路证据复核失败：{error}") from error
            elif args.workflow_action == 'import-simulation':
                from .workflow import import_simulation
                try:
                    state = import_simulation(Store(args.spec), args.session, args.actor, args.base_revision)
                except (KeyError, TypeError, IndexError, StopIteration) as error:
                    raise ValueError("Invalid simulation record: " + str(error)) from error
                result = {'status':'simulation_record_saved', 'actor':args.actor, 'revision':state['revision']}
            elif args.workflow_action == 'inbox':
                from .workflow_discussion import inbox
                result=inbox(Store(args.spec),args.revision)
            elif args.workflow_action == 'reply':
                from .workflow_discussion import post
                result=post(Store(args.spec),dict(revision=args.revision,topic=args.topic,
                    after=args.after,reply_to=args.reply_to,text=args.text),host=True)[-1]
            elif args.workflow_action == 'record':
                observation, _ = read_spec(args.observation)
                state = Store(args.spec).record(observation, args.observation.resolve().parent)
                result = {'status':'host_record_saved', 'revision':state['revision']}
            else:
                state=Store(args.spec).load()
                result={'status':'workflow_records_valid', 'revision':state['revision'],
                        'stages':{s['id']:s['status'] for s in state['stages']},
                        'note':'记录一致性不等于工程/用户/工厂/实板通过'}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if args.workflow_action == 'run-circuit' and result['electrical']=='blocked':
                return 1
            return 0
        if args.command == "circuit":
            from . import circuit
            replay = args.circuit_action == "verify"
            try:
                if replay:
                    result = circuit.verify(args.manifest, args.design, args.study)
                else:
                    result = circuit.run(args.manifest, args.design, args.ngspice, args.output)
            except (KeyError, TypeError, IndexError, StopIteration, ImportError, BadZipFile,
                    ArithmeticError, EOFError) as error:
                raise ValueError(f"电路输入、依赖或波形异常：{error}") from error
            print(json.dumps(circuit.receipt(result,replay=replay),ensure_ascii=False,indent=2))
            return 0 if replay or not result["review"] else 1

        data, digest = read_spec(args.spec)
        if args.command.startswith("expansion-"):
            from .eda_runner import EdaError
            try:
                if args.command=="expansion-board":
                    from .devkit_board import create
                    result=create(data,args.generated,args.cli,args.output)
                elif args.command=="expansion-build":
                    from .devkit_build import build
                    result=build(data,args.hardware,args.pio_python,args.pio_core,args.output)
                elif args.command=="expansion-firmware":
                    from .devkit_firmware import prepare
                    values=prepare(data,args.hardware,args.output)
                    result={"status":"firmware_source_prepared","i2c_profile":values,"build":"not_run"}
                else:
                    from .devkit_sim import prepare
                    result=prepare(args.spec,args.hardware,args.source,args.build,args.output)
            except (EdaError,KeyError,IndexError,TypeError,StopIteration,ImportError,BadZipFile,subprocess.CalledProcessError) as error:
                raise ValueError("扩展板操作失败："+str(error)) from error
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0
        if args.command == "pcb-test":
            from .pcb_test import run
            try:
                report = run(data, args.spec.resolve().parent, args.output)
            except (KeyError, TypeError, IndexError, StopIteration, ImportError, BadZipFile) as error:
                raise ValueError("Invalid target PCB test structure: " + str(error)) from error
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.command == "simulation":
            from .simulation import check, markdown, observe, prepare
            try:
                if args.simulation_action == "prepare":
                    report = prepare(data, args.spec.resolve().parent, args.output)
                elif args.simulation_action == "observe":
                    observation, _ = read_spec(args.observation)
                    report = observe(data, args.spec.resolve().parent, observation,
                                     args.observation.resolve().parent, args.output)
                else:
                    report = check(data, args.spec.resolve().parent)
                    args.output.mkdir(parents=True, exist_ok=False)
                    write_json(args.output / "simulation-report.json", report)
                    (args.output / "simulation-report.md").write_text(markdown(report, data['candidate']), encoding="utf-8")
            except (KeyError, TypeError, StopIteration, IndexError, BadZipFile) as error:
                raise ValueError("Invalid simulation structure: " + str(error)) from error
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if args.simulation_action == "prepare" or report['ready_for_pcb_finalization_from_simulation_records'] else 1
        if args.command == "production":
            from .production import check, freeze, markdown, prepare
            try:
                if args.production_action == "prepare":
                    report = prepare(data, args.spec.resolve().parent, args.output, args.baseline.resolve() if args.baseline else None)
                elif args.production_action == "freeze":
                    report = freeze(data, args.spec.resolve().parent, args.output)
                else:
                    report = check(data, args.spec.resolve().parent)
                    args.output.mkdir(parents=True, exist_ok=False)
                    write_json(args.output / "production-report.json", report)
                    (args.output / "production-report.md").write_text(markdown(report), encoding="utf-8")
            except (KeyError, TypeError) as error:
                raise ValueError("Invalid manufacturing review structure: " + str(error)) from error
            print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
            return 0 if args.production_action == "prepare" or report["recorded_checks_complete"] else 1
        if args.command == "select":
            from .selection import prepare_handoff, select_modules, selection_markdown
            report = select_modules(data,chosen_model=args.choose_model)
            report["input_sha256"] = digest
            selected_spec = None
            if args.design_spec is not None:
                template, template_digest = read_spec(args.design_spec)
                report["handoff"], selected_spec = prepare_handoff(template, report)
                report["design_input_sha256"] = template_digest
            args.output.mkdir(parents=True,exist_ok=False)
            write_json(args.output/"selection-report.json",report)
            (args.output/"selection-report.md").write_text(selection_markdown(report),encoding="utf-8")
            if selected_spec is not None:
                write_json(args.output/"selected-spec.json",selected_spec)
            print(json.dumps({"status":report["status"],"selected":report["selected"]["model"] if report["selected"] else None,
                "primary_recommendation":report["primary_recommendation"],
                "recommendations":[{"model":p["model"],"role":p["role"],"why_consider":p["why_consider"]} for p in report["recommendations"]],
                "alternatives":report["alternatives"],"questions":report["questions"],"findings":report["findings"],
                "handoff":report.get("handoff")},ensure_ascii=False,indent=2))
            return 2 if report["status"]=="invalid" else 0 if report["status"] in ("recommended","selected") and report.get("handoff",{}).get("status")!="blocked" else 1
        if args.command == "revise" and args.output.resolve().is_relative_to(args.project.resolve(strict=True).parent):
            raise ValueError("Output cannot be inside the source project")
        change_report = None
        if args.command == "changes" or getattr(args, "baseline", None) is not None:
            from .changes import change_markdown, compare_specs
            baseline, baseline_digest = read_spec(args.baseline)
            change_report = compare_specs(baseline, data)
            change_report.update(baseline_input_sha256=baseline_digest, candidate_input_sha256=digest)
            if args.command == "changes" or change_report["status"] == "blocked":
                if args.output is not None:
                    args.output.mkdir(parents=True, exist_ok=False)
                    write_json(args.output / "change-report.json", change_report)
                    (args.output / "change-report.md").write_text(change_markdown(change_report), encoding="utf-8")
                print(json.dumps(change_report, ensure_ascii=False, indent=2))
                return 1 if change_report["status"] == "blocked" else 0
        if args.command == "revise":
            from .eda_runner import EdaError
            from .revise import revise
            try:
                result = revise(baseline, data, args.project, args.cli, args.output, pcb=args.pcb)
            except (EdaError, KeyError, TypeError, IndexError) as error:
                print("嘉立创改版失败：" + str(error), file=sys.stderr)
                return 2
            print(json.dumps({key:result[key] for key in ("status", "pcb", "firmware", "user", "production", "physical")}))
            return 0
        selection = None
        if args.command in ("plan","generate") and args.choose_model is not None and args.selection is None:
            raise ValueError("CHOICE_REQUIRES_SELECTION: --choose-model requires --selection")
        if args.command in ("plan","generate") and args.selection is not None:
            from .selection import check_selection_for_spec, select_modules
            request, request_digest = read_spec(args.selection)
            selection = select_modules(request,chosen_model=args.choose_model)
            selection["input_sha256"] = request_digest
            check_selection_for_spec(data,selection)
        if args.command == "plan":
            from .planner import build_plan
            plan = build_plan(data)
            if selection is not None:
                plan["selection"] = selection
            args.output.mkdir(parents=True,exist_ok=False)
            write_json(args.output/"plan.json",plan)
            if change_report is not None:
                write_json(args.output / "change-report.json", change_report)
            print(json.dumps({"status":"plan_ready","recipe":plan["recipe"],"parts":len(plan["parts"]),"eda":"not_run"},ensure_ascii=False))
            return 0
        if args.command == "generate":
            from .eda_runner import EdaError, generate
            try:
                report = generate(data,args.cli,args.output,selection=selection,cache_dir=args.cache_dir)
            except EdaError as error:
                if change_report is not None and (args.output / "generation-report.json").is_file():
                    write_json(args.output / "change-report.json", change_report)
                print("EDA 生成失败："+str(error),file=sys.stderr)
                return 2
            if change_report is not None:
                write_json(args.output / "change-report.json", change_report)
            print(json.dumps(report,ensure_ascii=False,indent=2))
            return 0
        report = validate(data)
        report["input_sha256"] = digest
        if args.output is not None:
            write_outputs(args.output, data, report)
            if change_report is not None:
                write_json(args.output / "change-report.json", change_report)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return {"spec_checks_passed": 0, "blocked": 1, "invalid": 2}[report["status"]]
    except (OSError, ValueError, RecursionError) as error:
        print("规格检查失败：" + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
