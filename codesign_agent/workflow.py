"""Local engineering workflow, immutable revisions and scoped recheck requests.

This tracks the host's real work. It never runs EDA/builds or invents approvals.
The web interface can request changes; execution evidence is imported by the host.
"""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import os
import threading

from .production import fields, identifier, need, read_json, sha, string, write_json

STAGES = [
    ('inventory', '硬件盘点', []), ('requirements', '需求确认', ['inventory']),
    ('solution', '方案选择', ['requirements']),
    ('circuit', '电路与连接设计', ['solution']), ('firmware', '程序设计', ['solution']),
    ('agent_test', 'Agent自测', ['circuit', 'firmware']),
    ('user_test', '用户仿真验收', ['agent_test']),
    ('pcb', 'PCB设计与检查', ['circuit']),
    ('manufacturing', '制造审核', ['pcb', 'user_test']),
    ('physical', '实板验证', ['manufacturing']),
    ('delivery', '项目交付', ['physical', 'user_test']),
]
STAGE_IDS = {r[0] for r in STAGES}
FORMS = {
    'development_board': {'title': '成品开发板 + 扩展板', 'custom': '扩展板',
        'deliverables': ['准确板卡型号/硬件版本及来源', '连接、供电与装配资料', '自设计扩展板的嘉立创EDA原生工程、BOM/C编号与制造文件']},
    'module': {'title': '主控模组 + 定制底板', 'custom': '模组底板',
        'deliverables': ['准确模组型号及资料', '底板嘉立创EDA原生工程', '原生BOM/准确C编号、制造文件与审核资料']},
    'chip': {'title': '裸芯片 + 定制主板', 'custom': '完整主板',
        'deliverables': ['准确主控/最小系统与电气依据', '主板嘉立创EDA原生工程', '原生BOM/准确C编号、制造文件与审核资料']},
}
AREAS = {
    'requirements': ('产品行为/主控方案', STAGE_IDS - {'inventory'}),
    'pins': ('引脚/通信接口', {'circuit', 'firmware', 'agent_test', 'user_test', 'pcb', 'manufacturing', 'physical', 'delivery'}),
    'power': ('供电/器件', {'solution', 'circuit', 'firmware', 'agent_test', 'user_test', 'pcb', 'manufacturing', 'physical', 'delivery'}),
    'mechanical': ('尺寸/外壳/安装', {'pcb', 'manufacturing', 'physical', 'delivery'}),
    'firmware': ('程序行为', {'firmware', 'agent_test', 'user_test', 'physical', 'delivery'}),
    'documentation': ('仅说明文字', set()),
}
STATUSES = {'pending', 'in_progress', 'awaiting_user', 'blocked', 'completed', 'not_applicable', 'stale'}
KINDS = {'design_record', 'tool_execution', 'agent_execution', 'user_feedback', 'factory_reply', 'physical_measurement'}


def now(): return datetime.now(timezone.utc).isoformat()


def configuration(delivery, firmware):
    fields(delivery, ['form', 'custom_pcb', 'rationale', 'purchased'], 'hardware delivery')
    need(delivery['form'] in FORMS and type(delivery['custom_pcb']) is bool, 'Invalid hardware form/custom_pcb')
    need(delivery['custom_pcb'] or delivery['form'] == 'development_board', 'Module/chip forms require a custom PCB')
    string(delivery['rationale'], 'hardware rationale')
    need(isinstance(delivery['purchased'], list), 'Purchased hardware must be a list')
    seen = set()
    for item in delivery['purchased']:
        fields(item, ['id', 'model', 'locked', 'source', 'note'], 'purchased hardware')
        identifier(item['id'], 'purchased ID'); need(item['id'] not in seen, 'Duplicate purchased hardware'); seen.add(item['id'])
        for key in ['model', 'source', 'note']: string(item[key], key)
        need(type(item['locked']) is bool, 'Hardware lock must be boolean')
    fields(firmware, ['generate', 'reference', 'modification', 'runnable'], 'firmware options')
    need(all(type(firmware[key]) is bool for key in ('generate','reference','runnable')), 'Firmware options must be independent booleans')
    need(firmware['modification'] in ('forbidden', 'allowed', 'not_applicable'), 'Invalid reference modification permission')
    need(firmware['reference'] or firmware['modification'] == 'not_applicable', 'No reference source: modification must be not_applicable')


def applicable(stage, state):
    if stage in ('pcb', 'manufacturing') and not state['delivery']['custom_pcb']: return False
    if stage == 'firmware' and not state['firmware']['generate']: return False
    if stage == 'user_test' and not state['firmware']['runnable']: return False
    return True


def validate(state, base):
    need(state['workflow_version'] == '0.1', 'Unsupported workflow version')
    fields(state['project'], ['id', 'title'], 'project')
    identifier(state['project']['id'], 'project ID'); string(state['project']['title'], 'project title')
    configuration(state['delivery'], state['firmware'])
    need({r['id'] for r in state['stages']} == STAGE_IDS and len(state['stages']) == len(STAGES), 'Incomplete/duplicate workflow stages')
    for row in state['stages']:
        fields(row, ['id', 'status', 'note', 'blockers', 'evidence', 'stale_reason'], 'stage')
        need(row['status'] in STATUSES, 'Invalid stage state')
        string(row['note'], 'stage note'); need(isinstance(row['blockers'], list) and all(isinstance(v,str) and v for v in row['blockers']), 'Invalid blockers')
        need(isinstance(row['evidence'], list), 'Evidence must be a list')
        for proof in row['evidence']:
            fields(proof, ['path', 'sha256', 'kind', 'description'], 'workflow evidence')
            string(proof['description'], 'evidence description'); need(proof['kind'] in KINDS, 'Invalid evidence kind')
            relative=Path(proof['path']); need(not relative.is_absolute() and relative.parts and relative.parts[0]=='evidence', 'Evidence must be inside snapshot evidence/')
            path=(base/relative).resolve(); need(path.is_relative_to((base/'evidence').resolve()) and path.is_file(), 'Evidence path escapes snapshot or is missing')
            need(sha(path)==proof['sha256'], 'Workflow evidence changed: '+proof['path'])
        if not applicable(row['id'], state):
            need(row['status']=='not_applicable', 'Non-applicable stage must be explicit')
        else: need(row['status']!='not_applicable', 'Applicable stage cannot be skipped')
        if row['status']=='completed':
            need(row['evidence'] and not row['blockers'], 'Completed stage needs evidence and no unresolved blockers')
            required={'user_test':'user_feedback','manufacturing':'factory_reply','physical':'physical_measurement'}.get(row['id'])
            need(not required or any(e['kind']==required for e in row['evidence']), 'Agent/other evidence cannot replace '+str(required))
            deps=next(deps for key,_,deps in STAGES if key==row['id'])
            by_id={s['id']:s for s in state['stages']}
            need(all(by_id[d]['status'] in ('completed','not_applicable') for d in deps if applicable(d,state)),
                 'Completed stage has unresolved upstream dependencies')
    delivery=next(r for r in state['stages'] if r['id']=='delivery')
    if delivery['status']=='completed':
        need(all(r['status'] in ('completed','not_applicable') for r in state['stages']), 'Delivery still has open stage gates')
    return state


def normalize(state):
    for row in state['stages']:
        if not applicable(row['id'],state):
            row.update(status='not_applicable', stale_reason='')
        elif row['status']=='not_applicable': row.update(status='pending', evidence=[], blockers=[], stale_reason='')


def preview(state, change):
    fields(change, ['base_revision', 'stage', 'areas', 'note', 'configuration'], 'change request')
    need(change['base_revision']==state['revision'], 'Revision conflict: reload before saving')
    need(change['stage'] in STAGE_IDS, 'Unknown stage')
    string(change['note'], 'change note')
    need(len(change['note'])<=12000, 'Change note too long')
    need(isinstance(change['areas'],list) and change['areas'] and all(a in AREAS for a in change['areas']), 'Choose a valid change area')
    result=deepcopy(state)
    affected=set().union(*(AREAS[a][1] for a in change['areas']))
    if change['configuration'] is not None:
        need(change['stage']=='solution', 'Configuration changes belong to solution')
        fields(change['configuration'],['delivery','firmware'],'configuration')
        d=change['configuration']['delivery']; f=change['configuration']['firmware']; configuration(d,f)
        before={p['id']:p for p in state['delivery']['purchased'] if p['locked']}
        after={p['id']:p for p in d['purchased']}
        need(all(key in after and after[key]['model']==p['model'] and after[key]['locked'] for key,p in before.items()), 'Locked purchased hardware cannot be silently replaced')
        if d!=state['delivery']: affected |= STAGE_IDS-{'inventory','requirements'}
        if f!=state['firmware']: affected |= AREAS['firmware'][1]
        result.update(delivery=deepcopy(d), firmware=deepcopy(f))
    normalize(result)
    affected={s for s in affected if applicable(s,result)}
    return result, [key for key,_,_ in STAGES if key in affected]


class Store:
    def __init__(self, root):
        self.root=Path(root).resolve(); self.lock=threading.RLock()

    def load(self, revision=None):
        head=read_json(self.root/'HEAD.json')
        revision=head['revision'] if revision is None else revision
        need(type(revision) is int and 1<=revision<=head['revision'], 'Unknown revision')
        path=self.root/'revisions'/f'{revision:06d}.json'
        state=read_json(path)
        need(state['revision']==revision, 'Revision identity differs')
        if revision==head['revision']: need(sha(path)==head['sha256'], 'HEAD revision bytes changed')
        return validate(state,self.root)

    def _save(self,state):
        validate(state,self.root)
        path=self.root/'revisions'/f"{state['revision']:06d}.json"
        with path.open('x',encoding='utf-8') as handle:
            import json
            handle.write(json.dumps(state,ensure_ascii=False,indent=2)+'\n')
        temp=self.root/'HEAD.tmp'
        write_json(temp,{'revision':state['revision'],'sha256':sha(path)})
        os.replace(temp,self.root/'HEAD.json')
        return state

    def view(self,revision=None):
        state=self.load(revision)
        stages=[]
        for key,title,deps in STAGES:
            row=deepcopy(next(s for s in state['stages'] if s['id']==key))
            row.update(title=title, dependencies=[d for d in deps if applicable(d,state)])
            stages.append(row)
        return dict(state=state, stages=stages, forms=FORMS,
            areas={k:v[0] for k,v in AREAS.items()},
            history=[{'revision':s['revision'],'created_at':s['created_at'],'event':s['event']} for s in (self.load(i) for i in range(1,self.load()['revision']+1))],
            current_revision=self.load()['revision'])

    def change(self, change):
        with self.lock:
            old=self.load(); state,affected=preview(old,change)
            next(s for s in state['stages'] if s['id']==change['stage'])['note']=change['note']
            for row in state['stages']:
                if row['id'] in affected:
                    row.update(status='stale',stale_reason=f"版本{old['revision']+1}修改请求：需宿主实施并重新验证；保留旧证据。")
            state.update(revision=old['revision']+1,created_at=now(),event={
                'kind':'change_request','stage':change['stage'],'areas':change['areas'],'note':change['note'],
                'affected':affected,'execution':'pending_host_execution'})
            return self._save(state)

    def record(self, observation, base):
        with self.lock:
            fields(observation,['base_revision','stage','status','note','blockers','evidence'],'host stage record')
            old=self.load(); need(observation['base_revision']==old['revision'],'Revision conflict: reload before recording')
            need(observation['stage'] in STAGE_IDS and observation['status'] in STATUSES-{'stale','not_applicable'}, 'Invalid host result')
            state=deepcopy(old); row=next(s for s in state['stages'] if s['id']==observation['stage'])
            row.update(status=observation['status'], note=observation['note'], blockers=observation['blockers'],
                       evidence=self._copy_evidence(observation['evidence'],base), stale_reason='')
            # A newly replaced result invalidates dependent results even when the
            # host did not first submit a UI request. Old proof remains visible.
            affected=set(); frontier=[row['id']]
            while frontier:
                dependency=frontier.pop()
                for key,_,deps in STAGES:
                    if dependency in deps and key not in affected:
                        affected.add(key);frontier.append(key)
            for child in state['stages']:
                if child['id'] in affected and applicable(child['id'],state) and child['status']!='pending':
                    child.update(status='stale',stale_reason='上游阶段导入了新结果，需要复核此阶段。')
            state.update(revision=old['revision']+1,created_at=now(),event={'kind':'host_record','stage':row['id'],'note':row['note']})
            return self._save(state)

    def _copy_evidence(self,rows,base):
        result=[]
        for item in rows:
            fields(item,['path','sha256','kind','description'],'source evidence')
            source=(base/item['path']).resolve(); need(source.is_file() and sha(source)==item['sha256'],'Source evidence missing/changed')
            name='evidence/'+item['sha256']+source.suffix.lower()
            dest=self.root/name
            if not dest.exists(): dest.write_bytes(source.read_bytes())
            need(sha(dest)==item['sha256'],'Copied evidence changed')
            result.append(dict(item,path=name))
        return result


def prepare(manifest,base,output):
    fields(manifest,['workflow_version','project','delivery','firmware','stages'],'workflow manifest')
    output=output.resolve(); need(not output.exists(),'Workflow output already exists')
    need(manifest['workflow_version']=='0.1','Unsupported workflow version')
    configuration(manifest['delivery'],manifest['firmware'])
    output.mkdir(parents=True); (output/'revisions').mkdir(); (output/'evidence').mkdir()
    store=Store(output); state=deepcopy(manifest)
    for row in state['stages']:
        row['evidence']=store._copy_evidence(row['evidence'],base)
        row['stale_reason']=''
    normalize(state)
    state.update(revision=1,created_at=now(),event={'kind':'prepared','note':'真实工程记录初始化；未执行新的EDA/构建/验收。'})
    store._save(state)
    return {'status':'workflow_prepared','revision':1,'output':str(output),'hardware_form':state['delivery']['form']}
