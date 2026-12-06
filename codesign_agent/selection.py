"""Evidence-backed module selection, separate from schematic recipe support."""

import copy
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re

from .planner import build_plan
from .spec import validate
from .recommendations import apply_choice, build_recommendations
from .family import generation_support


CATALOG = Path(__file__).with_name('catalog') / 'esp32-selection.json'
FIELDS = {'families', 'allowed_models', 'requested_model', 'min_flash_kib', 'min_sram_kib',
          'min_psram_kib', 'antenna', 'ambient_c', 'supply_v', 'max_size_mm',
          'required_features', 'gpios', 'objective', 'purchase'}
FEATURES = {'wifi_2_4ghz', 'ble', 'bluetooth_classic', 'dual_core', 'uart', 'i2c', 'spi',
            'i2s', 'pwm', 'adc', 'usb_device', 'usb_host', 'usb_serial_jtag'}
LIMITS = [
    '仅比较已核实目录中的 ESP32 模组，不覆盖所有 ESP32，也不覆盖 STM32、裸片或开发板。',
    '推荐依据为声明需求与数据手册；运行内存、实时性能、功耗、软件迁移和外设并发/复用尚未验证。',
    'SRAM 为物理总容量（C3 其中 16KiB 用于缓存），不是应用可分配空间；需求预算须另含系统/缓存/预留。',
    '体积仅检查模组本体长宽高；没有计算天线净空、外接天线、连接器或整板面积。',
    '价格和库存仅依据输入报价，未自动查询市场；单价不含天线、外围、PCB、税费或运费。',
    '默认禁止绑带脚用于普通 GPIO；R8 按未启用 ECC 的 65°C/8MiB 配置筛选，不自动启用 ECC。',
    '选型支持不等于工程已验证；PCB 天线 S3-WROOM-1 的已核实 N/R2/R8 型号可尝试系列规则，使用时核对器件/符号/封装；其他系列仍需适配。',
]


def _number(value, minimum=0):
    return type(value) in (int, float) and minimum <= value <= 1e9 and math.isfinite(value)


def _keys(value, keys):
    return isinstance(value, dict) and set(value) == set(keys)


def _strings(value):
    return isinstance(value, list) and all(isinstance(x, str) and x for x in value) and len(value) == len(set(value))


def select_modules(request, *, today=None, chosen_model=None):
    today = today or datetime.now(timezone(timedelta(hours=8))).date()
    catalog_bytes = CATALOG.read_bytes()
    catalog = json.loads(catalog_bytes)
    models = {v['model']: v for v in catalog['variants']}
    findings, questions, candidates = [], [], []
    report = {'selection_version':'0.1', 'report_version':'0.2', 'status':'invalid', 'basis':'declared_requirements_and_datasheet',
              'evaluated_on':today.isoformat(), 'selected':None, 'alternatives':[], 'findings':findings,
              'questions':questions, 'candidates':candidates, 'catalog_sources':catalog['sources'],
              'catalog_version':catalog['catalog_version'], 'catalog_sha256':hashlib.sha256(catalog_bytes).hexdigest(), 'limits':LIMITS,
              'primary_recommendation':None,'recommendations':[],
              'checks':{'selection':'not_run', 'eda':'not_run', 'firmware_build':'not_run', 'hardware_test':'not_run'}}

    def add(code, path, message):
        findings.append({'code':code, 'path':path, 'message':message})

    if not _keys(request, ['selection_version','project','sources','requirements']):
        add('STRUCTURE','/', '需要 selection_version/project/sources/requirements，且不允许未知字段。')
        return report
    if request['selection_version'] != '0.1':
        add('VERSION','/selection_version','仅支持 0.1。')
    project = request['project']
    if (not _keys(project, ['id','title','purpose'])
            or not isinstance(project.get('id'),str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',project['id'])
            or not isinstance(project.get('title'),str) or not project['title'].strip()
            or project.get('purpose') not in ('design','test_fixture')):
        add('STRUCTURE','/project','需要有效 id/title/purpose；purpose 为 design 或 test_fixture。')
        return report
    else:
        report['project'] = project
    sources = {}
    if not isinstance(request['sources'],list):
        add('STRUCTURE','/sources','需要来源数组。')
    else:
        for i, source in enumerate(request['sources']):
            if (not _keys(source,['id','kind','description']) or not isinstance(source.get('id'),str)
                    or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',source['id'])
                    or source.get('kind') not in ('requirement','reference','datasheet','measurement','test_fixture')
                    or not isinstance(source.get('description'),str) or not source['description'].strip()):
                add('STRUCTURE',f'/sources/{i}','来源格式无效。')
            elif source['id'] in sources:
                add('DUPLICATE_SOURCE',f'/sources/{i}','来源 ID 重复。')
            else:
                sources[source['id']] = source
    if not _keys(request['requirements'], FIELDS):
        add('STRUCTURE','/requirements','需求字段必须完整提供；未知需求使用 unknown fact。')
        return report
    values = {}
    for key, fact in request['requirements'].items():
        path = '/requirements/'+key
        if (not _keys(fact,['status','value','sources','question'])
                or fact.get('status') not in ('confirmed','proposed','unknown')
                or not _strings(fact.get('sources'))
                or not (fact.get('question') is None or isinstance(fact['question'],str) and fact['question'].strip())):
            add('STRUCTURE',path,'事实需要 status/value/sources/question。')
            continue
        if any(s not in sources for s in fact['sources']):
            add('MISSING_SOURCE',path,'引用了不存在的来源。')
        if fact['status'] == 'confirmed' and not fact['sources']:
            add('MISSING_EVIDENCE',path,'确认需求必须保留来源。')
        if project.get('purpose') == 'design' and any(sources.get(s,{}).get('kind') == 'test_fixture' for s in fact['sources']):
            add('FIXTURE_IN_DESIGN',path,'实际设计不能引用合成测试来源。')
        if fact['status'] != 'confirmed':
            if fact['status'] == 'unknown' and fact['value'] is not None:
                add('UNKNOWN_HAS_VALUE',path,'未知值必须为 null。')
            if not fact['question']:
                add('MISSING_QUESTION',path,'待确认项需要具体确认问题。')
            else:
                questions.append({'path':path,'question':fact['question']})
        values[key] = fact['value']
    if findings:
        return report
    if questions:
        report.update(status='blocked')
        return report

    validators = {
        'families':lambda v:_strings(v) and bool(v) and set(v) <= {'esp32','esp32-c3','esp32-s3'},
        'allowed_models':lambda v:v is None or _strings(v) and bool(v) and set(v) <= models.keys(),
        'requested_model':lambda v:v is None or isinstance(v,str) and bool(v.strip()),
        **{k:lambda v:type(v) is int and 0 <= v <= 1_000_000 for k in ('min_flash_kib','min_sram_kib','min_psram_kib')},
        'antenna':lambda v:v in ('pcb','external','either'),
        'ambient_c':lambda v:_keys(v,['min','max']) and all(_number(x,-100) and x <= 200 for x in v.values()) and v['min'] <= v['max'],
        'supply_v':lambda v:_keys(v,['min','max']) and all(_number(x) for x in v.values()) and 0 < v['min'] <= v['max'],
        'max_size_mm':lambda v:v is None or isinstance(v,list) and len(v)==3 and all(_number(x) and x > 0 for x in v),
        'required_features':lambda v:_strings(v) and set(v) <= FEATURES,
        'objective':lambda v:v in ('least_memory_surplus','lowest_quoted_price'),
        'gpios':lambda v:isinstance(v,list) and all(_keys(p,['gpio','direction']) and type(p['gpio']) is int and 0 <= p['gpio'] <= 48 and p['direction'] in ('input','output') for p in v) and len(v)==len({p['gpio'] for p in v}),
    }
    for key, rule in validators.items():
        if not rule(values[key]):
            add('REQUIREMENT_VALUE','/requirements/'+key,'不支持或格式错误的需求值。')
    purchase, quotes = values['purchase'], {}
    if purchase is not None:
        if (not _keys(purchase,['quantity','max_unit_cny','quotes']) or type(purchase.get('quantity')) is not int
                or not 1 <= purchase['quantity'] <= 1_000_000
                or not (purchase['max_unit_cny'] is None or _number(purchase['max_unit_cny']))
                or not isinstance(purchase.get('quotes'),list)):
            add('PURCHASE_VALUE','/requirements/purchase','需要采购数量、单价上限（或 null）和报价列表。')
        else:
            for i, quote in enumerate(purchase['quotes']):
                path = f'/requirements/purchase/value/quotes/{i}'
                if (not _keys(quote,['model','unit_cny','quantity','available_quantity','source','as_of','valid_until'])
                        or not isinstance(quote.get('model'),str) or quote['model'] not in models
                        or not _number(quote.get('unit_cny')) or type(quote.get('quantity')) is not int or quote['quantity'] < 1
                        or type(quote.get('available_quantity')) is not int or quote['available_quantity'] < 0
                        or not isinstance(quote.get('source'),str) or quote['source'] not in sources):
                    add('QUOTE_VALUE',path,'型号/价格/数量/来源格式无效。')
                    continue
                try:
                    if not all(isinstance(quote[k],str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',quote[k]) for k in ('as_of','valid_until')):
                        raise ValueError()
                    start, end = date.fromisoformat(quote['as_of']), date.fromisoformat(quote['valid_until'])
                    if start > end:
                        raise ValueError()
                except ValueError:
                    add('QUOTE_DATE',path,'报价日期必须为有效起止日期 YYYY-MM-DD。')
                    continue
                if quote['model'] in quotes:
                    add('DUPLICATE_QUOTE',path,'同一型号只接受一份明确有效的报价。')
                if project['purpose'] == 'design' and sources[quote['source']]['kind'] == 'test_fixture':
                    add('FIXTURE_IN_DESIGN',path,'实际设计不能使用合成报价。')
                quotes[quote['model']] = quote
    if findings:
        return report
    report['confirmed_requirements'] = values
    report['requirement_facts'] = copy.deepcopy(request['requirements'])
    report['requirement_sources'] = copy.deepcopy(request['sources'])
    if values['objective'] == 'lowest_quoted_price' and purchase is None:
        report.update(status='blocked')
        questions.append({'path':'/requirements/purchase','question':'请提供限定候选的采购数量、有效报价和库存；无法按容量猜测最低价格。'})
        return report

    for part in catalog['variants']:
        reasons = []
        def reject(code, message):
            reasons.append({'code':code,'message':message,'source':part['source']})
        if part['family'] not in values['families']:
            reject('FAMILY','不在允许家族内。')
        if values['allowed_models'] is not None and part['model'] not in values['allowed_models']:
            reject('MODEL_SCOPE','不在限定候选内。')
        if values['requested_model'] is not None and part['model'] != values['requested_model']:
            reject('EXPLICIT_MODEL','未指定此型号。')
        for field, key in [('flash_kib','min_flash_kib'),('sram_kib','min_sram_kib'),('psram_kib','min_psram_kib')]:
            if part[field] < values[key]:
                reject('MEMORY',f'{field}: {part[field]}KiB < {values[key]}KiB。')
        if values['antenna'] != 'either' and part['antenna'] != values['antenna']:
            reject('ANTENNA','天线形式不符。')
        for key in ('ambient_c','supply_v'):
            if values[key]['min'] < part[key]['min'] or values[key]['max'] > part[key]['max']:
                reject('TEMPERATURE' if key=='ambient_c' else 'SUPPLY',f'{key} 超出 {part[key]}。')
        if values['max_size_mm'] is not None and any(a>b for a,b in zip(part['size_mm'],values['max_size_mm'])):
            reject('SIZE','模组本体尺寸超出约束（按目录轴顺序，不自动旋转）。')
        missing = set(values['required_features']) - set(part['features'])
        if missing:
            reject('FEATURES','缺少集成功能：'+', '.join(sorted(missing)))
        usb = set(values['required_features']) & {'usb_device','usb_host','usb_serial_jtag'}
        usb_pins = {19,20} if part['family']=='esp32-s3' else {18,19} if part['family']=='esp32-c3' else set()
        for pin in values['gpios']:
            gpio = pin['gpio']
            if gpio not in part['exposed_gpios']:
                reject('GPIO_NOT_EXPOSED',f'GPIO{gpio} 未在此模组引出。')
            elif gpio in part['unavailable_gpios']:
                reject('PSRAM_PIN',f'GPIO{gpio} 已被此型号的 PSRAM 占用。')
            elif gpio in part['strapping_gpios']:
                reject('STRAPPING_POLICY',f'GPIO{gpio} 为绑带脚；当前普通 GPIO 策略禁止使用。')
            elif pin['direction']=='output' and gpio in part['input_only_gpios']:
                reject('INPUT_ONLY',f'GPIO{gpio} 只能输入。')
            elif usb and gpio in usb_pins:
                reject('USB_PIN',f'GPIO{gpio} 与请求的 USB 功能冲突。')
        candidate = {**part, 'status':'rejected' if reasons else 'eligible', 'reasons':reasons,
                     'generation_support':generation_support(part['model'])}
        if not reasons and purchase is not None:
            quote = quotes.get(part['model'])
            if (quote is None or quote['quantity'] != purchase['quantity']
                    or not date.fromisoformat(quote['as_of']) <= today <= date.fromisoformat(quote['valid_until'])):
                candidate.update(status='needs_evidence')
                reject('QUOTE_MISSING_OR_STALE','缺少适用于采购数量且当前有效的报价。')
            else:
                candidate['quote'] = quote
                if quote['available_quantity'] < purchase['quantity']:
                    reject('STOCK','声明库存不足。')
                if purchase['max_unit_cny'] is not None and quote['unit_cny'] > purchase['max_unit_cny']:
                    reject('PRICE_LIMIT','报价超出单价上限。')
                if reasons:
                    candidate.update(status='rejected')
        candidates.append(candidate)
    if values['requested_model'] is not None and values['requested_model'] not in models:
        add('UNSUPPORTED_MODEL','/requirements/requested_model','目录没有这个准确型号，不自动替换。')
    uncertain = [p['model'] for p in candidates if p['status']=='needs_evidence']
    eligible = [p for p in candidates if p['status']=='eligible']
    report['checks']['selection'] = 'evaluated'
    if uncertain:
        report.update(status='blocked')
        questions.append({'path':'/requirements/purchase','question':'补充这些技术可行候选的有效报价，或明确缩小候选范围。','models':uncertain})
        return report
    if not eligible:
        report.update(status='no_match')
        questions.append({'path':'/requirements','question':'目录内无匹配项；查看逐型号排除原因，核实需求或扩展已验证目录。'})
        return report
    if values['requested_model'] is not None:
        finalists = eligible
        rationale = '指定型号通过声明约束检查；没有自动更换为其他型号。'
    elif values['objective']=='lowest_quoted_price':
        cheapest = min(p['quote']['unit_cny'] for p in eligible)
        finalists = [p for p in eligible if p['quote']['unit_cny']==cheapest]
        rationale = '在限定目录及有效报价中满足硬约束且采购单价最低；不代表整板总成本最低。'
    else:
        dimensions = ('flash_kib','sram_kib','psram_kib')
        finalists = [p for p in eligible if not any(
            all(q[k] <= p[k] for k in dimensions) and any(q[k] < p[k] for k in dimensions) for q in eligible)]
        rationale = '按 Flash/SRAM/PSRAM 容量取满足需求的最小余量前沿，不推断价格或跨架构性能。'
    report.update(rationale=rationale, alternatives=sorted(p['model'] for p in finalists))
    build_recommendations(report,eligible,finalists)
    if len(finalists) != 1:
        report.update(status='needs_choice')
        questions.append({'path':'/requirements/requested_model','question':'候选之间存在并列或取舍，请补充天线/家族/预算限制，或明确选择一个准确型号。','models':report['objective_finalists']})
        return apply_choice(report,chosen_model) if chosen_model is not None else report
    selected = finalists[0]
    report.update(status='recommended', selected=selected)
    report['selection_decision']={'method':'objective_unique','model':selected['model']}
    return apply_choice(report,chosen_model) if chosen_model is not None else report


def check_selection_for_spec(data, selection):
    if selection['status'] not in ('recommended','selected'):
        raise ValueError('SELECTION_GATE: '+selection['status'])
    if selection['project']['purpose'] != 'design':
        raise ValueError('SYNTHETIC_SELECTION: cannot drive a real design')
    if selection['selected']['generation_support'] not in ('limited_recipe','runtime_match'):
        raise ValueError('GENERATION_NOT_ADAPTED: selected module has no verified schematic recipe')
    checked = validate(data)
    if checked['status'] != 'spec_checks_passed':
        raise ValueError('SPEC_GATE: design template must pass shared-spec checks')
    facts = {f['id']:f['value'] for f in data['facts']}
    controller = next(c for c in data['components'] if c['role']=='controller')
    if facts[controller['model_fact']] != selection['selected']['model']:
        raise ValueError('MODEL_LOCK_CONFLICT: design model differs from selected model')
    # The input requirements are embedded by select_modules, not inferred from prose.
    requirements = selection['confirmed_requirements']
    actual = {(int(re.fullmatch(r'(?:GPIO|IO)(\d+)',p['name']).group(1)),p['direction'])
              for p in data['pins'] if p['component']==controller['id'] and re.fullmatch(r'(?:GPIO|IO)(\d+)',p['name'])}
    if not {(p['gpio'],p['direction']) for p in requirements['gpios']} <= actual:
        raise ValueError('GPIO_HANDOFF_CONFLICT: requested GPIOs are absent or have a different direction')
    for rail in data['rails']:
        voltage = facts[rail['voltage_fact']]
        if voltage['min_v'] < requirements['supply_v']['min'] or voltage['max_v'] > requirements['supply_v']['max']:
            raise ValueError('SUPPLY_HANDOFF_CONFLICT: actual supply exceeds selection request envelope')
    return build_plan(data)


def prepare_handoff(data, selection):
    """Preserve a checked template; never silently migrate a different board/model."""
    try:
        plan = check_selection_for_spec(data,selection)
    except ValueError as error:
        return {'status':'blocked','reason':str(error)}, None
    return {'status':'ready','recipe':plan['recipe']}, copy.deepcopy(data)


def selection_markdown(report):
    def text(value):
        return str(value).replace('|','\\|').replace('\n',' ')
    lines=['# ESP32 模组选型报告', '', '状态：`'+report['status']+'`', '']
    primary=report.get('primary_recommendation')
    if primary:
        lines += ['主推荐：**'+primary+'**', '']
    if report['selected']:
        p=report['selected']
        label='已明确选择' if report['status']=='selected' else '当前推荐'
        if report['status']=='selected' or not primary:
            lines += [label+'：**'+p['model']+'**', '']
        lines += [report['rationale'], '',
                  f"Flash {p['flash_kib']/1024:g}MiB / SRAM {p['sram_kib']}KiB / PSRAM {p['psram_kib']/1024:g}MiB；天线 {p['antenna']}。", '',
                  '原理图生成支持：`'+p['generation_support']+'`。', '']
    if report.get('handoff'):
        lines += ['工程交接：`'+report['handoff']['status']+'`。'+text(report['handoff'].get('reason','')), '']
    for item in report['findings']:
        lines += ['- `'+item['code']+'` '+text(item['path'])+'：'+text(item['message'])]
    for item in report['questions']:
        lines += ['- 待确认 '+text(item['path'])+'：'+text(item['question'])]
        if item.get('models'):
            lines += ['  候选：'+', '.join(item['models'])]
    if report.get('recommendations'):
        roles={'primary':'主推荐','alternative':'备选','tied':'并列待选','chosen':'已选择'}
        lines += ['', '## 推荐与备选', '',
                  '以下型号均满足当前声明的硬约束。先选型，再按项目完成工程适配和验证。历史案例不作为本项目的通过结果。', '',
                  '| 定位 | 型号 | 考虑它的理由 | 工程准备情况 |', '| --- | --- | --- | --- |']
        for option in report['recommendations']:
            support={'limited_recipe':'已有受限配方，运行时重新核对', 'runtime_match':'可复用系列规则，运行时匹配后验证'}.get(option['verification']['generation_support'],'需要适配原理图配方')
            lines += [f"| {roles[option['role']]} | {option['model']} | {text(option['why_consider'])} | {support} |"]
        if report.get('recommendation_overflow'):
            lines += ['', f"另有 {report['recommendation_overflow']} 个并列型号未在摘要展开，完整名单见待确认项和 objective_finalists。"]
        for option in report['recommendations']:
            lines += ['', '### '+roles[option['role']]+'：'+option['model'], '', '优势与适用条件：', '']
            lines += ['- '+text(item) for item in option['advantages']]
            lines += ['', '取舍与待核实事项：', '']+['- '+text(item) for item in option['tradeoffs']]
            lines += ['', '验证状态：官方资料已核对；本项目的原理图、编译和实板检查均未执行。', '']
            cases=option['verification']['historical_cases']
            if not cases:
                lines += ['没有可引用的历史工程验证案例；这不阻止资料选型和明确选择。', '']
            for case in cases:
                lines += ['历史案例：'+text(case['scope']), '',
                          '证据状态：`'+case['status']+'`；记录：`'+text(case['report'])+'`。', '']
                fmt=case.get('format_summary')
                if fmt:
                    lines += [f"历史格式诊断：{fmt['error']} error / {fmt['warning']} warning / {fmt['info']} info。", '']
            lines += ['选定后的验证计划：', '']+[f'{i}. '+text(step) for i,step in enumerate(option['next_steps'],1)]
    if report['candidates']:
        lines += ['', '## 实际比较结果', '', '| 型号 | Flash / PSRAM (MiB) | SRAM (KiB) | 天线 | 状态与原因 |',
                  '| --- | --- | --- | --- | --- |']
        for p in report['candidates']:
            reason='；'.join(r['message'] for r in p['reasons']) or '满足已声明约束'
            lines += [f"| {p['model']} | {p['flash_kib']/1024:g} / {p['psram_kib']/1024:g} | {p['sram_kib']} | {p['antenna']} | {p['status']}：{text(reason)} |"]
    lines += ['', '## 官方资料', '']
    for source in report['catalog_sources']:
        lines += [f"- [{source['id']} v{source['version']}]({source['url']})，PDF 页码 {', '.join(map(str,source['pages']))}。"]
    lines += ['', '## 范围与限制', '']+['- '+limit for limit in report['limits']]
    return '\n'.join(lines)+'\n'
