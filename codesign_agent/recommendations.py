"""Explain feasible choices without inheriting historical tests as project passes."""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERIFICATION_CASES = Path(__file__).with_name('catalog') / 'verification-cases.json'
FEATURE_LABELS = {'bluetooth_classic':'传统蓝牙', 'dual_core':'双核', 'usb_device':'USB Device',
                  'usb_host':'USB Host', 'usb_serial_jtag':'USB Serial/JTAG', 'ble':'BLE'}


def verification_status(part):
    history = []
    try:
        registry = json.loads(VERIFICATION_CASES.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        registry = {'cases':[]}
    if not isinstance(registry,dict) or not isinstance(registry.get('cases'),list):
        registry={'cases':[]}
    for case in registry['cases']:
        if case['model'] != part['model']:
            continue
        path = (ROOT/case['report']).resolve()
        evidence = {'scope':case['scope'], 'report':case['report'], 'sha256':case['sha256'],
                    'status':'unavailable', 'checks':{}}
        if path.is_relative_to(ROOT) and path.is_file():
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() == case['sha256']:
                actual = json.loads(raw)
                evidence.update(status=actual['status'], checks=actual['checks'],
                                format_summary=actual.get('format_summary'))
            else:
                evidence['status'] = 'hash_mismatch'
        history.append(evidence)
    return {'datasheet':'reviewed', 'generation_support':part['generation_support'],
            'historical_cases':history,
            'this_project':{name:'not_run' for name in ('eda','schematic_drc','format','firmware_build','hardware_test')}}


def _growth(part, reference, fields):
    return all(part[k] >= reference[k] for k in fields) and any(part[k] > reference[k] for k in fields)


def build_recommendations(report, eligible, finalists, *, chosen_model=None):
    """Use declared objectives for the primary; use named differences for backups."""
    if not eligible:
        return
    values = report['confirmed_requirements']
    primary = finalists[0] if len(finalists)==1 else None
    report['primary_recommendation'] = primary['model'] if primary else None
    report['objective_finalists'] = sorted(p['model'] for p in finalists)
    report['recommendation_policy'] = {
        'primary':'user objective only; recipe availability never overrides it',
        'backups':'up to three distinct feasible choices: memory headroom, valid quote, verified recipe, antenna, or family',
        'ties':'no arbitrary primary; show tied choices and preserve needs_choice',
        'tested_models_only':False,
    }
    chosen = []
    def add(part, role, reason):
        if len(chosen)<4 and part['model'] not in {p['model'] for p,_,_ in chosen}:
            chosen.append((part,role,reason))
    if primary:
        add(primary,'primary',report['rationale'])
    if chosen_model and (not primary or chosen_model!=primary['model']):
        add(next(p for p in eligible if p['model']==chosen_model),'chosen','你已明确选择此型号，后续按它进行适配与验证。')
    if not primary:
        for part in sorted(finalists,key=lambda p:p['model']):
            add(part,'tied','在当前目标下并列，尚无依据决定哪个更合适。')
    reference = primary or sorted(finalists,key=lambda p:p['model'])[0]
    # Fixed family/antenna candidates provide a direct capacity comparison first.
    same = [p for p in eligible if p['family']==reference['family'] and p['antenna']==reference['antenna']]
    for field, label in [('flash_kib','Flash 容量余量'),('psram_kib','PSRAM 容量余量')]:
        growth = [p for p in same if p[field]>reference[field] and _growth(p,reference,('flash_kib','psram_kib','sram_kib'))]
        if growth:
            part = min(growth,key=lambda p:(p[field],p['flash_kib'],p['psram_kib'],p['model']))
            add(part,'alternative',label+'更大，适合需求进一步增长时评估。')
    quoted = [p for p in eligible if 'quote' in p and 'quote' in reference and p['quote']['unit_cny'] < reference['quote']['unit_cny']]
    if quoted:
        add(min(quoted,key=lambda p:(p['quote']['unit_cny'],p['model'])),'alternative','有效采购报价更低，容量与其他取舍见下表。')
    ready = [p for p in eligible if p['generation_support']=='limited_recipe']
    if ready:
        add(ready[0],'alternative','已有受限生成配方，可评估能否复用已有开发基础。')
    # When memory options are exhausted, show a different permitted antenna choice.
    other_antenna = [p for p in eligible if p['family']==reference['family'] and p['antenna']!=reference['antenna']]
    if other_antenna:
        part = min(other_antenna,key=lambda p:(sum(abs(p[k]-reference[k]) for k in ('flash_kib','psram_kib','sram_kib')),p['model']))
        add(part,'alternative','采用另一种允许的天线形式，适合不同安装条件。')
    other_family = [p for p in eligible if p['family']!=reference['family']]
    if other_family:
        part = min(other_family,key=lambda p:(sum(abs(p[k]-reference[k]) for k in ('flash_kib','psram_kib','sram_kib')),p['model']))
        add(part,'alternative','另一种满足当前需求的 ESP32 家族，可比较功能、尺寸及软件适配取舍。')
    # Do not pad the list with excluded or indistinguishable parts just to reach four.
    report['recommendation_overflow'] = max(0,len(finalists)-sum(p['model'] in report['objective_finalists'] for p,_,_ in chosen)) if not primary else 0
    options=[]
    for part,role,reason in chosen:
        advantages, tradeoffs = [], []
        for field, key, label in [('flash_kib','min_flash_kib','Flash'),('psram_kib','min_psram_kib','PSRAM'),('sram_kib','min_sram_kib','SRAM')]:
            amount = part[field]
            if amount > values[key]:
                advantages.append(f'{label} {amount:g}KiB，超过声明下限 {amount-values[key]:g}KiB，可保留容量余量。')
            elif amount == values[key] and amount > 0:
                tradeoffs.append(f'{label} 恰好达到声明下限，未额外预留容量；预算变化需重新评估。')
            if primary and part[field] > primary[field]:
                advantages.append(f'{label} 比主推荐多 {part[field]-primary[field]:g}KiB。')
            elif primary and part[field] < primary[field]:
                tradeoffs.append(f'{label} 比主推荐少 {primary[field]-part[field]:g}KiB，仍满足当前声明下限。')
        if part['antenna']=='pcb':
            advantages.append('模组自带 PCB 天线，无需另选外接天线。')
            tradeoffs.append('需要保证 PCB 天线净空及外壳安装条件。')
        else:
            advantages.append('带外接天线连接器，可另选天线及安装位置。')
            tradeoffs.append('还需选择兼容天线，并核实连接、安装与合规条件。')
        extra = set(part['features']) - set(reference['features'])
        if extra:
            advantages.append('相对比较基准还具备：'+', '.join(FEATURE_LABELS.get(x,x) for x in sorted(extra))+'。')
        lost = set(reference['features']) - set(part['features'])
        if lost:
            tradeoffs.append('相对比较基准不具备：'+', '.join(FEATURE_LABELS.get(x,x) for x in sorted(lost))+'；这些不是本次必需功能。')
        if primary and part['size_mm'][0]*part['size_mm'][1] < primary['size_mm'][0]*primary['size_mm'][1]:
            advantages.append('模组本体投影面积小于主推荐；不包含天线净空及整板空间。')
        if part['family'] != reference['family']:
            tradeoffs.append('家族/处理器架构不同，现有固件及二进制不能直接视为兼容。')
        if 'quote' not in part:
            tradeoffs.append('没有当前有效采购报价，不能判断价格优势。')
        else:
            q=part['quote']
            advantages.append(f"输入报价 {q['unit_cny']:g}元/个，适用数量 {q['quantity']}，有效至 {q['valid_until']}。")
            if primary and 'quote' in primary and q['unit_cny']>primary['quote']['unit_cny']:
                tradeoffs.append(f"输入单价比主推荐高 {q['unit_cny']-primary['quote']['unit_cny']:g}元。")
        if part['generation_support']=='limited_recipe':
            advantages.append('已有外接供电 GPIO 接口原型的生成配方；是否覆盖此项目仍需检查。')
        elif part['generation_support']=='runtime_match':
            advantages.append('可复用 S3-WROOM-1 系列基础电路；使用时精确查库并检查引脚与封装。')
            tradeoffs.append('运行时匹配和本项目生成检查尚未执行；系列支持不代表该型号已实板验证。')
        else:
            tradeoffs.append('尚无经过验证的原理图配方；选定后需要工程适配和检查。')
        if part['unavailable_gpios']:
            tradeoffs.append('此配置的 PSRAM 占用 GPIO：'+', '.join(map(str,part['unavailable_gpios']))+'。')
        tradeoffs.append(f"目录环境温度范围 {part['ambient_c']['min']} 至 {part['ambient_c']['max']}°C；运行性能与功耗待测。")
        steps = ['核对该订货型号的符号、封装、供电与引脚限制。',
                 '检查系列配方覆盖范围，并运行时核对器件与封装。' if part['generation_support'] in ('limited_recipe','runtime_match') else '适配该型号的电路配方和工具库。',
                 '生成工程后回读全部连接，执行 DRC、格式检查与保存重开复验。',
                 '若需要固件，适配配置并进行真实编译和接口检查。',
                 '制造后按本项目需求验证供电、启动、功能和稳定性。']
        options.append({'model':part['model'],'role':role,'why_consider':reason,
                        'advantages':advantages,'tradeoffs':tradeoffs,'datasheet_source':part['source'],
                        'flash_kib':part['flash_kib'],'sram_kib':part['sram_kib'],'psram_kib':part['psram_kib'],
                        'antenna':part['antenna'],'size_mm':part['size_mm'],'core':part['core'],
                        'verification':verification_status(part), 'next_steps':steps})
    report['recommendations']=options
    report['alternatives']=[o['model'] for o in options if o['role']!='primary']
    report['next_action']='choose_then_adapt_and_verify'


def apply_choice(report, chosen_model):
    if not isinstance(chosen_model,str) or not chosen_model.strip():
        raise ValueError('CHOICE_VALUE: provide an exact model name')
    if report['status'] not in ('recommended','needs_choice'):
        raise ValueError('CHOICE_GATE: resolve missing evidence or conflicting requirements first')
    part = next((p for p in report['candidates'] if p['model']==chosen_model and p['status']=='eligible'),None)
    if part is None:
        raise ValueError('CHOICE_NOT_ELIGIBLE: model does not satisfy the current request')
    report.update(status='selected', selected=part,
                  selection_decision={'method':'explicit_choice','model':chosen_model})
    eligible=[p for p in report['candidates'] if p['status']=='eligible']
    finalists=[p for p in eligible if p['model'] in report['objective_finalists']]
    build_recommendations(report,eligible,finalists,chosen_model=chosen_model)
    report['questions']=[q for q in report['questions'] if q['path']!='/requirements/requested_model']
    return report
