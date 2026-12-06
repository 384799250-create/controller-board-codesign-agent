"""Version-bound manufacturing review records and immutable file snapshots.

This checks local bytes and recorded decisions, not a factory's identity or the
truth of its reply. The host must read actual sources and perform engineering
checks. No upload, order, payment, approval service or physical test is run.
"""
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]*\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
ROLES = {'fabrication', 'bom', 'cpl_smd', 'cpl_tht', 'panel_drawing', 'firmware_image', 'additional'}
LIMITS = [
    'Checks hashes, normalized BOM/CPL and recorded review completeness; does not authenticate a supplier or interpret raw engineering evidence.',
    'The host must read the cited replies/drawings and run the applicable checks; accepted records alone do not prove manufacturability.',
    'Only the supplied baseline is protected. This tool does not discover prior revisions or grant design-change, communication, ordering or payment permission.',
    'PCB/PCBA trial release records do not imply physical verification or mass-production qualification.',
]


def need(value, message):
    if not value:
        raise ValueError(message)


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    def pairs(items):
        result={}
        for key,value in items:
            need(key not in result, 'Duplicate JSON key: '+key)
            result[key]=value
        return result
    def nonfinite(value):
        raise ValueError('Non-finite JSON: '+value)
    raw=path.read_bytes();need(len(raw)<=2_000_000, 'Review JSON exceeds 2MB')
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=pairs, parse_constant=nonfinite)


def fields(value, keys, at):
    need(isinstance(value,dict) and set(value)==set(keys), 'Unexpected/missing fields at '+at)


def string(value, at):
    need(isinstance(value,str) and bool(value.strip()), 'Expected nonempty string: '+at)


def identifier(value, at):
    need(isinstance(value,str) and ID.fullmatch(value), 'Invalid ID: '+at)


def number(value):
    need(not isinstance(value,bool), 'Boolean is not a coordinate')
    try:
        result=Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError('Invalid numeric coordinate') from error
    need(result.is_finite(), 'Non-finite numeric coordinate')
    return result


def file_path(base, relative, external=False):
    string(relative,'file path');path=Path(relative)
    need(external or not path.is_absolute(), 'Prepared review paths must be relative')
    path=(base/path).resolve()
    need(external or path.is_relative_to(base.resolve()), 'Prepared file escapes review directory')
    need(path.is_file(), 'Missing file: '+relative)
    return path


def candidate_hash(candidate):
    value={k:v for k,v in candidate.items() if k!='files'}
    value['files']=sorted(({k:v for k,v in row.items()if k!='path'} for row in candidate['files']),key=lambda r:r['id'])
    value['part_locks']=sorted(value['part_locks'],key=lambda r:r['designator'])
    value['issues']=sorted(value['issues'],key=lambda r:r['id'])
    return hashlib.sha256(dump(value)).hexdigest()


def inspect_candidate(candidate, base, external=False):
    fields(candidate, ['candidate_version','purpose','project_id','revision','stage','scope','coordinate_frame','part_locks','files','issues'], 'candidate')
    need(candidate['candidate_version']=='0.1', 'Unsupported manufacturing candidate version')
    need(candidate['purpose'] in ('actual','test_fixture'), 'Candidate purpose must be actual or test_fixture')
    need(candidate['stage'] in ('engineering_review','production_candidate'), 'Invalid candidate stage')
    identifier(candidate['project_id'],'project_id');string(candidate['revision'],'revision')
    scope=candidate['scope'];fields(scope,['assembly','panel','programming'],'scope')
    need(all(type(v) is bool for v in scope.values()), 'Scope values must be actual booleans')
    need(not scope['programming'] or scope['assembly'], 'Programming requires an assembly scope')
    frame=candidate['coordinate_frame'];fields(frame,['unit','view','translation_mm'],'coordinate_frame')
    need(frame['unit']=='mm' and frame['view']=='top', 'Normalize CPL to explicit mm/top view before review')
    need(isinstance(frame['translation_mm'],list) and len(frame['translation_mm'])==2, 'Expected XY translation')
    dx,dy=map(number,frame['translation_mm'])
    need(isinstance(candidate['files'],list) and candidate['files'], 'Candidate files required')
    files={};roles={};paths=set();file_ids=set()
    for row in candidate['files']:
        fields(row,['id','role','name','path','sha256'],'file');identifier(row['id'],'file ID')
        need(row['id'].casefold() not in file_ids, 'Duplicate/case-colliding file ID');file_ids.add(row['id'].casefold())
        need(row['role'] in ROLES, 'Unknown file role')
        string(row['name'],'file name')
        need(row['name']==Path(row['name']).name and not re.search(r'[\\/:]',row['name']) and row['name'] not in ('.','..'), 'File name must be a basename')
        need(isinstance(row['sha256'],str) and SHA.fullmatch(row['sha256']), 'Invalid SHA256')
        path=file_path(base,row['path'],external)
        need(path not in paths, 'Same file assigned twice');paths.add(path)
        need(sha(path)==row['sha256'], 'File bytes changed: '+row['id'])
        files[row['id']]=path;roles.setdefault(row['role'],[]).append(row['id'])
    need('fabrication' in roles, 'Fabrication files required')
    for role in ['bom','cpl_smd','cpl_tht','panel_drawing','firmware_image']:
        need(len(roles.get(role,[]))<=1, 'At most one normalized '+role+' file is supported')
    required=['bom','cpl_smd'] if scope['assembly'] else []
    if scope['panel']:required.append('panel_drawing')
    if scope['programming']:required.append('firmware_image')
    need(all(role in roles for role in required), 'Missing scope-required file role: '+','.join(required))
    need(scope['assembly'] or not any(role in roles for role in ('bom','cpl_smd','cpl_tht','firmware_image')), 'Assembly artifacts require assembly scope')
    bom={};cpl={}
    if scope['assembly']:
        path=files[roles['bom'][0]]
        with path.open(encoding='utf-8-sig',newline='')as f:
            reader=csv.DictReader(f)
            need(reader.fieldnames==['Comment','Designator','Footprint','嘉立创元件编号'], 'Normalize BOM to Comment,Designator,Footprint,嘉立创元件编号 with a header')
            for row in reader:
                need(None not in row and all(isinstance(v,str) and v.strip() for v in row.values()), 'Incomplete BOM row')
                need(re.fullmatch(r'C\d+',row['嘉立创元件编号']), 'BOM needs exact C number')
                for ref in re.split(r'[,\s]+',row['Designator'].strip()):
                    need(re.fullmatch(r'[A-Za-z]+\d+(?:_\d+)*',ref) and ref not in bom, 'Invalid/duplicate BOM designator')
                    bom[ref]={'model':row['Comment'],'code':row['嘉立创元件编号'],'footprint':row['Footprint']}
        for role in ('cpl_smd','cpl_tht'):
            if role not in roles:continue
            with files[roles[role][0]].open(encoding='utf-8-sig',newline='')as f:
                reader=csv.DictReader(f)
                need(reader.fieldnames==['Designator','Mid X','Mid Y','Layer','Rotation'], 'Normalize CPL columns before review')
                for row in reader:
                    need(None not in row and all(isinstance(v,str) and v.strip() for v in row.values()), 'Incomplete CPL row')
                    ref=row['Designator'];need(ref in bom and ref not in cpl,'Extra/duplicate CPL designator')
                    need(row['Layer'] in ('Top','Bottom'), 'CPL Layer must explicitly be Top or Bottom')
                    x,y,angle=map(number,[row['Mid X'],row['Mid Y'],row['Rotation']])
                    cpl[ref]={'x':str(x-dx),'y':str(y-dy),'layer':row['Layer'],'rotation':str((angle%360+360)%360),'group':role}
        need(bom and set(bom)==set(cpl), 'BOM/CPL designator sets differ; include THT CPL when BOM includes THT')
    need(isinstance(candidate['part_locks'],list),'part_locks must be a list');locked=set()
    for row in candidate['part_locks']:
        fields(row,['designator','model','code'],'part lock');ref=row['designator']
        need(ref not in locked and ref in bom,'Invalid/duplicate part lock');locked.add(ref)
        need(bom[ref]['model']==row['model'] and bom[ref]['code']==row['code'],'Locked part changed: '+ref)
    need(isinstance(candidate['issues'],list),'issues must be a list');seen=set()
    for row in candidate['issues']:
        fields(row,['id','question','required_origin'],'issue');identifier(row['id'],'issue ID');string(row['question'],'issue question')
        need(row['id'].casefold() not in seen,'Duplicate issue ID');seen.add(row['id'].casefold())
        need(row['required_origin'] in ('factory','local'),'Issue origin must be factory or local')
    return {'fingerprint':candidate_hash(candidate),'files':files,'bom':bom,'cpl':cpl}


def compare(candidate, baseline, current, previous):
    need(candidate['project_id']==baseline['project_id'], 'Baseline belongs to a different project')
    need(candidate['purpose']==baseline['purpose'] and candidate['scope']==baseline['scope'], 'Baseline purpose/scope changed; review scope explicitly in a separate task')
    old_locks={r['designator']:r for r in baseline['part_locks']};new_locks={r['designator']:r for r in candidate['part_locks']}
    need(all(new_locks.get(ref)==row for ref,row in old_locks.items()),'Baseline part lock removed or changed')
    old_issues={r['id']:r for r in baseline['issues']};new_issues={r['id']:r for r in candidate['issues']}
    need(all(new_issues.get(ref)==row for ref,row in old_issues.items()), 'Baseline engineering issue removed or weakened')
    old_files={r['id']:r for r in baseline['files']};new_files={r['id']:r for r in candidate['files']}
    file_changes=[]
    for key in sorted(old_files.keys()|new_files.keys()):
        if key not in old_files:kind='added'
        elif key not in new_files:kind='removed'
        elif any(old_files[key][k]!=new_files[key][k] for k in ('role','name','sha256')):kind='modified'
        else:continue
        file_changes.append({'id':key,'change':kind,'before_sha256':old_files.get(key,{}).get('sha256'),'after_sha256':new_files.get(key,{}).get('sha256')})
    part_changes=[];placement_changes=[];offsets=[]
    for ref in sorted(previous['bom'].keys()|current['bom'].keys()):
        old=previous['bom'].get(ref);new=current['bom'].get(ref)
        if old!=new:part_changes.append({'designator':ref,'before':old,'after':new})
    for ref in sorted(previous['cpl'].keys()|current['cpl'].keys()):
        old=previous['cpl'].get(ref);new=current['cpl'].get(ref)
        same=old and new and all(old[k]==new[k]for k in ('layer','rotation','group')) and all(abs(number(old[k])-number(new[k]))<=Decimal('.00001')for k in ('x','y'))
        if not same:placement_changes.append({'designator':ref,'before':old,'after':new})
        if old and new:offsets.append((number(new['x'])-number(old['x']),number(new['y'])-number(old['y'])))
    uniform=None
    if offsets and len(offsets)==len(current['cpl'])==len(previous['cpl']) and len(set(offsets))==1 and any(abs(v)>Decimal('.00001')for v in offsets[0]):
        uniform=[str(v)for v in offsets[0]]
    return {'baseline_sha256':previous['fingerprint'],'candidate_sha256':current['fingerprint'],'files':file_changes,'bom':part_changes,'placements':placement_changes,'unexplained_uniform_shift_mm':uniform,'declared_frame_changed':candidate['coordinate_frame']!=baseline['coordinate_frame'],'semantic_bom_cpl_changed':bool(part_changes or placement_changes),'prior_approvals_reusable':False}


def requirements(candidate, diff=None):
    rows=[('local_verification',{'local'},'Run and review the applicable local geometry/electrical/format checks for these exact files.'),
          ('factory_dfm',{'factory'},'Read the factory engineering/DFM approval for these exact production files.'),
          ('final_production_review',{'factory','local'},'Read the returned production drawing and independently reconcile files/BOM/CPL/origin/pin-1.')]
    if candidate['scope']['assembly']:rows.append(('materials_placement',{'factory'},'Confirm exact parts, assembly groups, supply rotation, soldering/MSL/reflow and THT handling.'))
    if candidate['scope']['panel']:rows.append(('panel_process',{'factory'},'Confirm panel/rail/MARK/tooling, antenna window, cutter radii, support and final depaneling.'))
    if candidate['scope']['programming']:rows.append(('programming',{'factory','local'},'Confirm exact firmware image/hash, target configuration, offsets and programming/inspection plan.'))
    if diff and diff['semantic_bom_cpl_changed']:rows.append(('design_change_review',{'local'},'Review the actual task/design authorization and revalidation for changed BOM or normalized placements.'))
    rows.extend(('issue_'+row['id'],{row['required_origin']},row['question'])for row in candidate['issues'])
    return rows


def prepare(candidate, base, output, baseline_path=None):
    current=inspect_candidate(candidate,base,external=True);baseline=None;previous=None;diff=None
    if baseline_path:
        doc=read_json(baseline_path);baseline=doc['candidate'];previous=inspect_candidate(baseline,baseline_path.parent)
        need(doc['candidate_sha256']==previous['fingerprint'],'Baseline candidate fingerprint changed')
        # Retain open engineering questions across revisions; never carry an acceptance.
        found={row['id'] for row in candidate['issues']}
        candidate=json.loads(json.dumps(candidate))
        candidate['issues'] += [row for row in baseline['issues'] if row['id'] not in found]
        current=inspect_candidate(candidate,base,external=True)
        diff=compare(candidate,baseline,current,previous)
    need(not output.exists(),'Output already exists; refusing overwrite')
    output.mkdir(parents=True)
    def copy_candidate(value, inspected, prefix):
        result=json.loads(json.dumps(value))
        for row in result['files']:
            path=Path(prefix)/row['id']/row['name'];target=output/path;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(inspected['files'][row['id']],target);need(sha(target)==row['sha256'],'Source changed while copying')
            row['path']=path.as_posix()
        return result
    snap=copy_candidate(candidate,current,'payload')
    baseline_record=None
    if baseline:baseline_record={'candidate':copy_candidate(baseline,previous,'baseline'),'candidate_sha256':previous['fingerprint']}
    checks=[{'id':key,'question':question,'status':'open','candidate_sha256':current['fingerprint'],'evidence_ids':[],'reviewed_by':None,'reviewed_at':None,'note':None}for key,origins,question in requirements(candidate,diff)]
    review={'review_version':'0.1','candidate':snap,'candidate_sha256':current['fingerprint'],'baseline':baseline_record,'evidence':[],'checks':checks}
    write_json(output/'review.json',review)
    report=check(review,output);write_json(output/'production-report.json',report)
    (output/'production-report.md').write_text(markdown(report),encoding='utf-8')
    return report


def check(review, base):
    fields(review,['review_version','candidate','candidate_sha256','baseline','evidence','checks'],'review')
    need(review['review_version']=='0.1','Unsupported review version')
    candidate=review['candidate'];current=inspect_candidate(candidate,base)
    need(review['candidate_sha256']==current['fingerprint'],'Candidate fingerprint changed; prepare a new revision')
    diff=None
    if review['baseline'] is not None:
        fields(review['baseline'],['candidate','candidate_sha256'],'baseline')
        old=review['baseline']['candidate'];previous=inspect_candidate(old,base)
        need(previous['fingerprint']==review['baseline']['candidate_sha256'],'Baseline fingerprint changed')
        diff=compare(candidate,old,current,previous)
    origins={};evidence_ids=set();need(isinstance(review['evidence'],list),'Evidence must be a list')
    for row in review['evidence']:
        fields(row,['id','kind','path','sha256','source','excerpt'],'evidence');identifier(row['id'],'evidence ID')
        need(row['id'].casefold() not in evidence_ids,'Duplicate/case-colliding evidence ID');evidence_ids.add(row['id'].casefold())
        need(row['kind'] in ('factory','local','test_fixture'),'Unknown evidence kind')
        need(candidate['purpose']=='test_fixture' or row['kind']!='test_fixture','Fixture evidence cannot approve actual production')
        string(row['source'],'evidence source');string(row['excerpt'],'evidence excerpt')
        need(isinstance(row['sha256'],str) and SHA.fullmatch(row['sha256']),'Invalid evidence SHA256')
        path=file_path(base,row['path']);need(sha(path)==row['sha256'],'Evidence bytes changed: '+row['id'])
        origins[row['id']]=row['kind']
    required={key:(types,question)for key,types,question in requirements(candidate,diff)}
    need(isinstance(review['checks'],list),'Checks must be a list');seen=set();blocked=[];accepted=[]
    for row in review['checks']:
        fields(row,['id','question','status','candidate_sha256','evidence_ids','reviewed_by','reviewed_at','note'],'check')
        key=row['id'];need(key in required and key not in seen,'Unknown/duplicate check ID');seen.add(key)
        need(row['question']==required[key][1],'Check question changed; preserve its scope')
        need(row['status'] in ('open','accepted','changes_requested','rejected'),'Invalid check status')
        need(isinstance(row['evidence_ids'],list) and all(isinstance(v,str)for v in row['evidence_ids']),'Evidence IDs must be a list')
        need(len(set(row['evidence_ids']))==len(row['evidence_ids']),'Duplicate evidence reference')
        need(all(v in origins for v in row['evidence_ids']),'Unknown evidence reference')
        if row['status']!='accepted':blocked.append({'id':key,'reason':row['status'],'action':row['question']});continue
        reason=None
        if row['candidate_sha256']!=current['fingerprint']:reason='Approval is for another candidate version'
        types={origins[v]for v in row['evidence_ids']}
        fixture=candidate['purpose']=='test_fixture' and types=={'test_fixture'}
        if not required[key][0]<=types and not fixture:reason='Required factory/local evidence origin missing'
        if not all(isinstance(row[k],str) and row[k].strip()for k in ('reviewed_by','reviewed_at','note')):reason='Reviewer, timestamp and decision note required'
        if reason is None:
            try:
                stamp=datetime.fromisoformat(row['reviewed_at']);need(stamp.utcoffset() is not None,'Review timestamp requires timezone')
            except ValueError:reason='Invalid timezone-aware review timestamp'
        if reason:blocked.append({'id':key,'reason':reason,'action':row['question']})
        else:accepted.append(key)
    need(seen==set(required),'Required checks missing: '+','.join(sorted(set(required)-seen)))
    if candidate['stage']!='production_candidate':blocked.append({'id':'candidate_stage','reason':'Engineering review files are not a final production candidate','action':'Prepare actual final factory production files as a new candidate; repeat affected checks.'})
    fixture=candidate['purpose']=='test_fixture'
    ready=not blocked
    return {'status':('test_fixture_records_complete'if fixture else'review_records_complete')if ready else'blocked',
            'project_id':candidate['project_id'],'revision':candidate['revision'],'purpose':candidate['purpose'],
            'candidate_sha256':current['fingerprint'],'recorded_checks_complete':ready,'release_eligible_from_records':ready and not fixture,
            'accepted_checks':accepted,'blockers':blocked,'change_comparison':diff,
            'files':[{k:v for k,v in row.items()if k!='path'}for row in candidate['files']],
            'parts':len(current['bom']),'placements':len(current['cpl']),
            'factory_authenticity_verified':False,'external_actions_performed':False,'physical_test':'not_run',
            'limits':LIMITS}


def markdown(report):
    lines=['# 制造审核记录检查','',f"状态：{report['status']}",f"版本：{report['revision']}",f"候选SHA256：{report['candidate_sha256']}",'',
           '这是文件及审核记录的一致性检查；工厂回复真实性与工程判断由宿主核实，工具不执行订单或付款。','']
    for row in report['blockers']:lines += [f"- {row['id']}: {row['reason']}", '  '+row['action']]
    if not report['blockers']:lines += ['约定记录完整；实板和量产资格另行验证。']
    if report['change_comparison']:
        diff=report['change_comparison'];lines += ['',f"文件变更{len(diff['files'])}，BOM变更{len(diff['bom'])}，归一坐标变更{len(diff['placements'])}。",f"未解释的整体偏移：{diff['unexplained_uniform_shift_mm']}"]
    lines += ['','## 范围']+['- '+v for v in report['limits']]
    return '\n'.join(lines)+'\n'


def freeze(review, base, output):
    report=check(review,base);need(not output.exists(),'Output already exists; refusing overwrite')
    output.mkdir(parents=True);write_json(output/'production-report.json',report)
    (output/'production-report.md').write_text(markdown(report),encoding='utf-8')
    if not report['recorded_checks_complete']:return report
    # Copy exactly the reviewed payload and cited evidence; never silently hash
    # modified data as a newly approved revision. No filenames come from IDs unchecked.
    files={};frozen=json.loads(json.dumps(review))
    candidates=[('files',frozen['candidate']['files'])]
    if frozen['baseline']:candidates.append(('baseline',frozen['baseline']['candidate']['files']))
    for prefix,rows in candidates:
        for row in rows:
            original=file_path(base,row['path']);path=Path(prefix)/row['id']/row['name'];target=output/path;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(original,target);need(sha(target)==row['sha256'],'Candidate changed during freeze')
            files[path.as_posix()]=row['sha256'];row['path']=path.as_posix()
    for row in frozen['evidence']:
        original=file_path(base,row['path']);path=Path('evidence')/row['id']/original.name;target=output/path;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,target);need(sha(target)==row['sha256'],'Evidence changed during freeze')
        files[path.as_posix()]=row['sha256'];row['path']=path.as_posix()
    need(check(frozen,output)['recorded_checks_complete'],'Relocated snapshot review failed')
    write_json(output/'review-record.json',frozen)
    write_json(output/'release-manifest.json',{'status':'test_fixture_not_for_production'if report['purpose']=='test_fixture'else'reviewed_file_snapshot',
        'candidate_sha256':report['candidate_sha256'],'review_record_sha256':sha(output/'review-record.json'),
        'input_review_canonical_sha256':hashlib.sha256(dump(review)).hexdigest(),
        'release_eligible_from_records':report['release_eligible_from_records'],'files_sha256':files,'limits':LIMITS})
    notice='TEST FIXTURE - NOT FOR PRODUCTION'if report['purpose']=='test_fixture'else'REVIEWED FILE SNAPSHOT - NO ORDER OR PAYMENT EXECUTED'
    (output/'READ_FIRST.txt').write_text(notice+'\n'+'\n'.join(LIMITS)+'\n',encoding='utf-8')
    name='test-fixture-snapshot.zip'if report['purpose']=='test_fixture'else'production-snapshot.zip'
    with zipfile.ZipFile(output/name,'x',compression=zipfile.ZIP_DEFLATED)as z:
        for path in sorted(output.rglob('*')):
            if path.is_file() and path.name!=name:z.write(path,path.relative_to(output).as_posix())
    with zipfile.ZipFile(output/name)as z:
        need(z.testzip() is None,'Snapshot ZIP failed CRC check')
        for path,digest in files.items():need(hashlib.sha256(z.read(path)).hexdigest()==digest,'Snapshot ZIP byte mismatch')
    return {**report,'snapshot':name,'snapshot_sha256':sha(output/name)}
